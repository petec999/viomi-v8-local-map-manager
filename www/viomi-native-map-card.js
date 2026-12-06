/* SPDX-License-Identifier: Apache-2.0
 * Read-only native archive card. No service calls, motion or map writes.
 * A live position is drawn only for a separately qualified native live source.
 */
(function () {
  "use strict";
  const entityId = (v, domain) => typeof v === "string" &&
    new RegExp("^" + domain + "\\.[a-z0-9_]+$").test(v);
  const number = v => typeof v === "number" && Number.isFinite(v);
  const integer = v => Number.isSafeInteger(v);
  const positiveId = v => integer(v) && v > 0 && v <= 0xffffffff;
  const sha = v => typeof v === "string" && /^[0-9a-f]{64}$/.test(v);
  const mac = v => typeof v === "string" && /^(?:[0-9a-f]{2}:){5}[0-9a-f]{2}$/i.test(v);
  const dimensions = a => integer(a?.grid_width) && integer(a?.grid_height) &&
    a.grid_width > 0 && a.grid_height > 0 && a.grid_width <= 16384 &&
    a.grid_height <= 16384 && a.grid_width * a.grid_height <= 8388608;
  function getCrop(a, full = false) {
    if (!dimensions(a)) return null;
    const w = a.grid_width, h = a.grid_height, c = a.content_crop;
    if (full || !Array.isArray(c) || c.length !== 4 || !c.every(integer) ||
        c[0] < 0 || c[1] < 0 || c[2] > w || c[3] > h ||
        c[2] <= c[0] || c[3] <= c[1]) return [0,0,w,h];
    return c.slice();
  }
  function sameFrame(a, w, h) {
    const b = a.bounds_and_resolution;
    if (!Array.isArray(b) || b.length !== 5 ||
        !b.every(v => number(v) && Math.abs(v) <= 100000)) return false;
    const [xmin,xmax,ymin,ymax,res] = b;
    if (!(res > 0 && res <= 100 && xmax > xmin && ymax > ymin)) return false;
    return Math.abs(xmax-xmin-w*res) <= Math.max(res*.05,w*res*1e-5) &&
      Math.abs(ymax-ymin-h*res) <= Math.max(res*.05,h*res*1e-5);
  }
  function liveDot(map, vacuum, crop, now = Date.now()/1000) {
    const a=map?.attributes, v=vacuum?.attributes;
    // The rc.10 archive provider never asserts these fields. A future qualified
    // producer must bind the live grid, active native identity and pose frame.
    // User configuration cannot turn these safeguards off.
    if (!a || !v || !crop || !dimensions(a) ||
        ["unknown","unavailable"].includes(map.state) ||
        !["cleaning","returning"].includes(vacuum.state) ||
        a.source !== "native_live" || a.snapshot_only !== false ||
        a.active_map_verified !== true || a.calibrated_navigation_image !== true ||
        a.display_model !== "mrpt_1_5_7_reference" ||
        v.position_frame !== "mrpt-reference" || v.position_source !== "get_curpos" ||
        v.map_conflict !== false || !positiveId(a.map_id) ||
        v.position_map_id !== a.map_id || !sha(a.map_identity) ||
        v.position_map_identity !== a.map_identity ||
        !mac(a.device_mac) || !mac(v.device_mac) ||
        a.device_mac.toLowerCase() !== v.device_mac.toLowerCase() ||
        !number(a.identity_verified_at) || !number(v.position_sampled_at) ||
        !number(now) || now-a.identity_verified_at > 45 || now-a.identity_verified_at < -5 ||
        now-v.position_sampled_at > 45 || now-v.position_sampled_at < -5 ||
        Math.abs(a.identity_verified_at-v.position_sampled_at) > 30 ||
        !number(v.position_x) || !number(v.position_y) ||
        !sameFrame(a,a.grid_width,a.grid_height)) return null;
    const [xmin,xmax,ymin,ymax,res] = a.bounds_and_resolution;
    const x=v.position_x, y=v.position_y, w=a.grid_width, h=a.grid_height;
    if (!(x>=xmin && x<xmax && y>=ymin && y<ymax)) return null;
    // Fractional image positions preserve sub-cell motion. Coordinates use
    // the same full frame as the image; crop is purely a display transform.
    const px=(x-xmin)/res, py=h-(y-ymin)/res;
    if (!(px>=0 && px<=w && py>=0 && py<=h)) return null;
    const [l,t,r,b]=crop;
    if (!(r>l && b>t && px>=l && px<=r && py>=t && py<=b)) return null;
    return {left:100*(px-l)/(r-l),top:100*(py-t)/(b-t),age:Math.max(0,now-v.position_sampled_at)};
  }
  function imageUrl(map, id) {
    const url=map?.attributes?.entity_picture;
    if (!entityId(id,"image") || typeof url!=="string" || url.length>2048) return null;
    const prefix="/api/image_proxy/"+id;
    if (url!==prefix && !url.startsWith(prefix+"?")) return null;
    if (/[\r\n#]/.test(url)) return null;
    // Force refresh when a local preview changes with the same access token.
    const a=map.attributes;
    const stamp=[map.state,a.display_model,a.archive_map_id,a.map_identity,
      a.grid_width,a.grid_height].map(v=>String(v??"")).join("|");
    return url+(url.includes("?")?"&":"?")+"v="+encodeURIComponent(stamp);
  }

  if (typeof module !== "undefined" && module.exports)
    module.exports={getCrop,liveDot,imageUrl};

  if (typeof HTMLElement === "undefined" || typeof customElements === "undefined") return;
  if (customElements.get("viomi-native-map-card")) return;
  class ViomiNativeMapCard extends HTMLElement {
    setConfig(config) {
      if (!entityId(config?.map_entity,"image") ||
          !entityId(config?.vacuum_entity,"vacuum") ||
          (config.full_map!==undefined && typeof config.full_map!=="boolean"))
        throw new Error("Provide an image map_entity and a vacuum_entity.");
      this.config={map_entity:config.map_entity,vacuum_entity:config.vacuum_entity,
                   full_map:config.full_map===true};
      this.update();
    }
    set hass(value) { this._hass=value; this.update(); }
    getCardSize() { return 5; }
    connectedCallback() {
      if (!this._timer) this._timer=setInterval(()=>this.update(),5000);
      this.update();
    }
    disconnectedCallback() { clearInterval(this._timer); this._timer=null; }
    build() {
      if (this._card) return;
      this.attachShadow({mode:"open"});
      const style=document.createElement("style");
      style.textContent="ha-card{padding:16px} h2{margin:0 0 8px;font-size:16px} .status{font-size:12px;color:var(--secondary-text-color);white-space:pre-line;overflow-wrap:anywhere} .viewport{position:relative;width:100%;overflow:hidden;margin:12px 0;background:#7f7f7f;border-radius:4px} img{position:absolute;max-width:none;display:block;image-rendering:pixelated} .dot{position:absolute;width:13px;height:13px;border-radius:50%;background:#e21c29;border:2px solid white;box-shadow:0 1px 5px #000b;transform:translate(-50%,-50%);pointer-events:none;box-sizing:border-box;z-index:2} [hidden]{display:none!important}";
      this._card=document.createElement("ha-card");
      const title=document.createElement("h2"); title.textContent="Viomi native map";
      this._status=document.createElement("div"); this._status.className="status";
      this._box=document.createElement("div"); this._box.className="viewport"; this._box.hidden=true;
      this._img=document.createElement("img"); this._img.alt="Native map";
      this._dot=document.createElement("span"); this._dot.className="dot"; this._dot.hidden=true;
      this._dot.setAttribute("role","img");
      this._img.addEventListener("load",()=>this.update());
      this._img.addEventListener("error",()=>{this._box.hidden=true;this._dot.hidden=true;
        this._status.textContent="Map image unavailable.";});
      this._box.append(this._img,this._dot);
      this._card.append(title,this._status,this._box); this.shadowRoot.append(style,this._card);
    }
    update() {
      if (!this.config || !this._hass) return;
      this.build();
      const map=this._hass.states[this.config.map_entity], v=this._hass.states[this.config.vacuum_entity];
      const a=map?.attributes;
      this._dot.hidden=true;
      const crop=getCrop(a,this.config.full_map), url=imageUrl(map,this.config.map_entity);
      if (!crop || !url || ["unknown","unavailable"].includes(map.state) ||
          !["native_archive","native_live"].includes(a.source)) {
        this._box.hidden=true; this._status.textContent="Native map unavailable."; return;
      }
      const [l,t,r,b]=crop, cw=r-l, ch=b-t;
      this._box.style.aspectRatio=cw+"/"+ch;
      this._img.style.width=100*a.grid_width/cw+"%";
      this._img.style.height=100*a.grid_height/ch+"%";
      this._img.style.left=-100*l/cw+"%"; this._img.style.top=-100*t/ch+"%";
      if (this._url!==url) {
        this._url=url;
        this._box.hidden=true;
        this._img.src=url;
      }
      const loaded=this._img.complete && this._img.naturalWidth===a.grid_width &&
        this._img.naturalHeight===a.grid_height;
      this._box.hidden=!loaded;
      const lines=[];
      if (a.snapshot_only===true || a.source==="native_archive") {
        lines.push("ARCHIVE — not live; navigation calibration unverified.");
        if (typeof a.archive_captured_at==="string") {
          const d=new Date(a.archive_captured_at);
          if (!Number.isNaN(d.getTime())) lines.push("Captured: "+d.toLocaleString());
        }
        if (typeof a.floor_label==="string") lines.push("Floor label: "+a.floor_label.slice(0,40));
      } else lines.push("Native map — position requires current identity and calibration.");
      const p=loaded?liveDot(map,v,crop):null;
      if (p) {
        this._dot.style.left=p.left+"%"; this._dot.style.top=p.top+"%"; this._dot.hidden=false;
        this._dot.title="Local get_curpos: "+Math.round(p.age)+" s ago";
        this._dot.setAttribute("aria-label",this._dot.title);
        lines.push("Robot position: "+Math.round(p.age)+" s ago (15 s target polling while active).");
      } else {
        const ts=v?.attributes?.position_sampled_at, age=Date.now()/1000-ts;
        if (number(ts) && age>=-5 && age<=45 && ["cleaning","returning"].includes(v?.state))
          lines.push("Local pose sampled "+Math.round(Math.max(0,age))+" s ago; marker withheld until map identity and frame are verified.");
        else lines.push("Position marker unavailable.");
      }
      lines.push(this.config.full_map?"Full frame":"Content fit with 5% padding (clipped at grid edges).");
      this._status.textContent=lines.join("\n");
    }
  }
  customElements.define("viomi-native-map-card",ViomiNativeMapCard);
  window.customCards=window.customCards||[];
  window.customCards.push({type:"viomi-native-map-card",name:"Viomi native map",description:"Read-only native archive view with guarded position projection."});
})();
