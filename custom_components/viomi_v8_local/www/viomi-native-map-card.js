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
  function sameRobot(registry, map, vacuum) {
    if (!entityId(map?.entity_id, "image") || !entityId(vacuum?.entity_id, "vacuum")) return false;
    const imageEntry = registry?.[map.entity_id], robotEntry = registry?.[vacuum.entity_id];
    const id = imageEntry?.device_id;
    return typeof id === "string" && /^[0-9a-f]{32}$/.test(id) && robotEntry?.device_id === id;
  }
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
  function liveDot(map, vacuum, crop, registry, now = Date.now()/1000) {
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
        !sameRobot(registry, map, vacuum) ||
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
  const colors=["#0072b2","#e69f00","#009e73","#cc79a7","#d55e00","#56b4e9"];
  function roomLegend(a) {
    if (a?.source!=="native_archive" || a.snapshot_only!==true ||
        a.candidate_interiors_only!==true || a.room_masks_verified!==false ||
        a.active_map_verified!==false || a.calibrated_navigation_image!==false ||
        !Array.isArray(a.candidate_rooms) || a.candidate_rooms.length<1 ||
        a.candidate_rooms.length>64 || !number(a.unassigned_area_m2) || a.unassigned_area_m2<0) return null;
    let last=-1;
    const rooms=[];
    for(const [i,r] of a.candidate_rooms.entries()){
      if(!integer(r?.room_id)||r.room_id<=last||r.room_id>255||!number(r.area_m2)||
         r.area_m2<0||r.color!==colors[i%colors.length])return null;
      last=r.room_id;
      rooms.push({id:r.room_id,area:r.area_m2,color:r.color});
    }
    return {rooms,unassigned:a.unassigned_area_m2};
  }
  function refreshText(a) {
    const labels={published:"Published",not_ready:"Skipped — robot not ready / HA status unavailable",
      capture_failed:"Capture failed",validation_failed:"Map validation refused",
      publication_refused:"Publication refused",publication_uncertain:"Publication uncertain — inspect local preview",local_failure:"Local refresh failed"};
    if (!a || a.source!=="native_archive" ||
        !Object.prototype.hasOwnProperty.call(labels,a.refresh_last_result) ||
        typeof a.refresh_last_finished_at!=="string") return null;
    const d=new Date(a.refresh_last_finished_at);
    if(Number.isNaN(d.getTime()))return null;
    let message="Last refresh attempt: "+labels[a.refresh_last_result]+" · "+d.toLocaleString();
    if(a.refresh_last_result==="published"&&a.refresh_matches_preview!==true)
      message+=" (not the displayed preview)";
    else if(a.refresh_last_result!=="published")
      message+="; displayed archive may be older.";
    return message;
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
      sha(a.preview_revision)?a.preview_revision:"",
      a.grid_width,a.grid_height].map(v=>String(v??"")).join("|");
    return url+(url.includes("?")?"&":"?")+"v="+encodeURIComponent(stamp);
  }

  if (typeof module !== "undefined" && module.exports)
    module.exports={getCrop,liveDot,imageUrl,roomLegend,refreshText};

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
      this._full=this.config.full_map;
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
      style.textContent="ha-card{padding:16px} h2{margin:0 0 8px;font-size:16px} .status{font-size:12px;color:var(--secondary-text-color);white-space:pre-line;overflow-wrap:anywhere} .toolbar{display:flex;justify-content:flex-end;margin-top:8px} button{font:inherit;color:var(--primary-text-color);background:var(--card-background-color);border:1px solid var(--divider-color);border-radius:8px;padding:5px 9px;cursor:pointer} .legend{display:flex;flex-wrap:wrap;gap:8px;font-size:12px;margin:8px 0} .room{display:inline-flex;align-items:center;gap:5px} .swatch{width:12px;height:12px;border-radius:3px;display:inline-block} .viewport{position:relative;width:100%;overflow:hidden;margin:12px 0;background:#7f7f7f;border-radius:4px} img{position:absolute;max-width:none;display:block;image-rendering:pixelated} .dot{position:absolute;width:13px;height:13px;border-radius:50%;background:#e21c29;border:2px solid white;box-shadow:0 1px 5px #000b;transform:translate(-50%,-50%);pointer-events:none;box-sizing:border-box;z-index:2} [hidden]{display:none!important}";
      this._card=document.createElement("ha-card");
      const title=document.createElement("h2"); title.textContent="Viomi native map";
      this._status=document.createElement("div"); this._status.className="status";
      const toolbar=document.createElement("div"); toolbar.className="toolbar";
      this._toggle=document.createElement("button");this._toggle.type="button";
      this._toggle.addEventListener("click",()=>{this._full=!this._full;this.update();});
      toolbar.append(this._toggle);
      this._legend=document.createElement("div");this._legend.className="legend";this._legend.hidden=true;
      this._box=document.createElement("div"); this._box.className="viewport"; this._box.hidden=true;
      this._img=document.createElement("img"); this._img.alt="Native map";
      this._dot=document.createElement("span"); this._dot.className="dot"; this._dot.hidden=true;
      this._dot.setAttribute("role","img");
      this._img.addEventListener("load",()=>this.update());
      this._img.addEventListener("error",()=>{this._box.hidden=true;this._dot.hidden=true;
        this._status.textContent="Map image unavailable.";});
      this._box.append(this._img,this._dot);
      this._card.append(title,this._status,toolbar,this._box,this._legend); this.shadowRoot.append(style,this._card);
    }
    update() {
      if (!this.config || !this._hass) return;
      this.build();
      const map=this._hass.states[this.config.map_entity], v=this._hass.states[this.config.vacuum_entity];
      const a=map?.attributes;
      this._dot.hidden=true;
      this._legend.replaceChildren();this._legend.hidden=true;
      this._toggle.textContent=this._full?"Fit map":"Full frame";
      const crop=getCrop(a,this._full), url=imageUrl(map,this.config.map_entity);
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
        lines.push(a.saved_floor_view===true?"SAVED FLOOR — archive view only; robot map unchanged.":"ARCHIVE — not live; navigation calibration unverified.");
        if (typeof a.archive_captured_at==="string") {
          const d=new Date(a.archive_captured_at);
          if (!Number.isNaN(d.getTime())) lines.push("Captured: "+d.toLocaleString());
        }
        if (typeof a.floor_label==="string") lines.push("Floor label: "+a.floor_label.slice(0,40));
        const refresh=refreshText(a);if(refresh)lines.push(refresh);
      } else lines.push("Native map — position requires current identity and calibration.");
      const legend=loaded?roomLegend(a):null;
      if(legend){
        lines.push("Candidate room interiors — not verified native masks.");
        for(const room of legend.rooms){
          const item=document.createElement("span");item.className="room";
          const swatch=document.createElement("span");swatch.className="swatch";
          swatch.style.backgroundColor=room.color;
          const label=document.createElement("span");
          label.textContent="Room "+room.id+" · "+room.area.toFixed(2)+" m² (est.)";
          item.append(swatch,label);this._legend.append(item);
        }
        const unassigned=document.createElement("span");
        unassigned.textContent="Unassigned · "+legend.unassigned.toFixed(2)+" m² (est.)";
        this._legend.append(unassigned);this._legend.hidden=false;
      }
      const p=loaded?liveDot(map,v,crop,this._hass.entities):null;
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
      lines.push(this._full?"Full frame":"Content fit with 5% padding (clipped at grid edges).");
      this._status.textContent=lines.join("\n");
    }
  }
  customElements.define("viomi-native-map-card",ViomiNativeMapCard);
  window.customCards=window.customCards||[];
  window.customCards.push({type:"viomi-native-map-card",name:"Viomi native map",description:"Read-only native archive view with guarded position projection."});
})();

// Separate admin card. Never act on the archive selector or a state refresh.
(function () {
  "use strict";
  if (typeof customElements === "undefined" || customElements.get("viomi-operations")) return;
  class ViomiOperations extends HTMLElement {
    setConfig(config) {
      if (!/^vacuum\.[a-z0-9_]+$/.test(config.entity)) throw Error("Vacuum required");
      this.config = config;
      this.proof = null;
      this.draw();
    }
    set hass(value) {
      const first = !this._hass;
      this._hass = value;
      if (first) this.draw();
    }
    getCardSize() { return this.proof ? 6 : 3; }
    async run(action, floor, rooms = []) {
      if (this.busy || !this._hass) return;
      const config = this.config;
      const msg = {type:"viomi_v8_local/operate", entity_id:config.entity, action};
      const pl = this._hass.language === "pl";
      if (action !== "inspect") {
        const proof = this.proof;
        if (!proof || (action === "clean" && !rooms.length)) return;
        const text = action === "switch"
          ? (pl ? "Robot jest już na wskazanej kondygnacji. Zapisać mapę i dwukrotnie zrestartować robota? "
                : "Robot already moved. Write this map and reboot the robot twice? ") + floor
          : (pl ? "Potwierdzam położenie robota i numery pokoi. Rozpocząć sprzątanie? "
                : "I verified robot location and room IDs. Start cleaning? ") + floor + " · " + rooms.join(", ");
        if (!window.confirm(text)) return;
        Object.assign(msg, {ticket:proof.ticket, active:proof.active, confirmed:true, floor, rooms});
      }
      this.busy = true;
      this.proof = null;
      this.note = pl ? "Trwa kontrola. Nie przenoś robota ani nie ponawiaj polecenia." :
        "Checking. Do not move the robot or repeat the request.";
      this.draw();
      try {
        const result = await this._hass.callWS(msg);
        if (this.config !== config) return;
        this.note = "";
        if (action === "inspect") this.proof = result;
        else if (action === "switch") this.note =
          (pl ? "Sprawdzono zapis mapy. Potwierdź pozycję przed startem. " :
                "Map readback verified. Check location before starting. ") + result.switched;
        else this.note = (pl ? "Robot przyjął polecenie. Obserwuj przebieg. " :
                               "Command acknowledged. Supervise cleaning. ") + result.acknowledged.join(", ");
      } catch (e) {
        this.note = e?.message || "Check the robot and bridge journal before retrying.";
      } finally {
        this.busy = false;
        this.draw();
      }
    }
    draw() {
      if (!this.config || !this._hass) return;
      const t = (en, pl) => this._hass.language === "pl" ? pl : en;
      const card = document.createElement("ha-card");
      card.style.cssText = "padding:16px;display:block;line-height:1.5";
      const add = (tag, text) => {
        const el = document.createElement(tag);
        el.textContent = text;
        card.append(el);
        return el;
      };
      const button = (text, fn) => {
        const el = add("button", text);
        el.style.cssText = "border:1px solid var(--divider-color);border-radius:12px;padding:10px 14px;" +
          "min-height:44px;background:var(--card-background-color);color:var(--primary-text-color);margin:4px;font:inherit";
        el.onclick = fn;
        return el;
      };
      add("strong", t("Rooms and maps · experimental", "Pokoje i mapy · eksperymentalne"));
      add("p", this.note || t("Requires the local bridge. Move the robot first. Keep stairs blocked.",
                               "Wymaga lokalnego mostka. Najpierw przenieś robota. Zabezpiecz schody."));
      if (!this.busy) button(t("Read robot map", "Odczytaj mapę robota"), () => this.run("inspect"));
      const proof = this.proof;
      if (proof) {
        add("p", t("On robot · ", "W robocie · ") + proof.active + " (#" + proof.map_id + ")" +
          t(" · station on ", " · stacja na ") + proof.dock);
        const chosen = new Set();
        for (const id of proof.rooms) {
          const label = this.config.room_names?.[proof.active]?.[id];
          const b = button((typeof label === "string" ? label + " " : "") + "#" + id, () => {
            if (chosen.has(id)) chosen.delete(id); else chosen.add(id);
            b.setAttribute("aria-pressed", String(chosen.has(id)));
            b.style.outline = chosen.has(id) ? "2px solid var(--primary-color)" : "none";
            clean.disabled = !chosen.size;
            clean.style.opacity = chosen.size ? "1" : "0.5";
          });
          b.setAttribute("aria-pressed", "false");
        }
        add("div", "");
        const clean = button(t("Clean selected rooms", "Sprzątaj wybrane pokoje"),
                             () => this.run("clean", proof.active, Array.from(chosen)));
        clean.disabled = true;
        clean.style.opacity = "0.5";
        if (proof.targets.length) add("p", t("Write map only · no cleaning", "Zapis mapy bez sprzątania"));
        for (const name of proof.targets)
          button(t("Load ", "Wczytaj ") + name, () => this.run("switch", name));
      }
      this.replaceChildren(card);
    }
  }
  customElements.define("viomi-operations", ViomiOperations);
})();
