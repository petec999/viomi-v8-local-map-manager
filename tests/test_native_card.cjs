/* Synthetic card tests. No browser, HA, network or device required. */
const test=require("node:test");
const assert=require("node:assert/strict");
const {getCrop,liveDot,imageUrl,roomLegend,refreshText}=require("../www/viomi-native-map-card.js");
const now=1000;
const identity="a".repeat(64);
const registry={
  "image.fixture":{device_id:"c".repeat(32)},
  "vacuum.fixture":{device_id:"c".repeat(32)}
};
function fixture(){
  return {
    map:{entity_id:"image.fixture",state:"2026-12-06T12:00:00+00:00",attributes:{
      source:"native_live",snapshot_only:false,active_map_verified:true,
      calibrated_navigation_image:true,display_model:"mrpt_1_5_7_reference",
      map_id:12345,map_identity:identity,
      identity_verified_at:990,grid_width:100,grid_height:80,
      bounds_and_resolution:[0,100,0,80,1],content_crop:[10,20,90,60],
      entity_picture:"/api/image_proxy/image.fixture?token=fixture"
    }},
    vacuum:{entity_id:"vacuum.fixture",state:"cleaning",attributes:{position_source:"get_curpos",
      position_frame:"mrpt-reference",map_conflict:false,position_map_id:12345,
      position_map_identity:identity,
      position_sampled_at:985,position_x:30,position_y:50}}
  };
}
test("crop preserves half-open frame, full-map and invalid fallback",()=>{
  const {map}=fixture(),a=map.attributes;
  assert.deepEqual(getCrop(a),[10,20,90,60]);
  assert.deepEqual(getCrop(a,true),[0,0,100,80]);
  for(const c of [[-1,0,99,80],[0,0,101,80],[10,10,10,30],[0,0,3.2,4],null])
    assert.deepEqual(getCrop({...a,content_crop:c}),[0,0,100,80]);
  assert.equal(getCrop({...a,grid_width:0}),null);
});
test("red dot follows the cropped y-down grid and 15 second samples",()=>{
  const {map,vacuum}=fixture(),c=getCrop(map.attributes);
  assert.deepEqual(liveDot(map,vacuum,c,registry,now),{left:25,top:25,age:15});
  vacuum.attributes.position_x=50;
  vacuum.attributes.position_y=40;
  vacuum.attributes.position_sampled_at=1000;
  map.attributes.identity_verified_at=1000;
  assert.deepEqual(liveDot(map,vacuum,c,registry,1015),{left:50,top:50,age:15});
  assert.equal(liveDot(map,vacuum,c,registry,1046),null);
});
test("archive, stale pose, different device or map, uncalibrated or out of frame hide marker",()=>{
  const mapCases=[
    {snapshot_only:true},{source:"native_archive"},{active_map_verified:false},
    {calibrated_navigation_image:false},{map_id:54321},{map_identity:"b".repeat(64)},
    {identity_verified_at:949},
    {bounds_and_resolution:[0,90,0,80,1]}
  ];
  for (const attrs of mapCases){
    const {map,vacuum}=fixture();Object.assign(map.attributes,attrs);
    assert.equal(liveDot(map,vacuum,getCrop(map.attributes),registry,now),null,JSON.stringify(attrs));
  }
  for(const attrs of [{position_sampled_at:949},{position_sampled_at:1006},
      {position_x:-1},{position_x:95},{position_y:90},{position_y:NaN},
      {position_frame:undefined},{position_source:"path"},{map_conflict:true},
      {position_map_identity:undefined},{position_map_id:0}]){
    const {map,vacuum}=fixture();Object.assign(vacuum.attributes,attrs);
    assert.equal(liveDot(map,vacuum,getCrop(map.attributes),registry,now),null,JSON.stringify(attrs));
  }
  const {map,vacuum}=fixture();vacuum.state="unavailable";
  assert.equal(liveDot(map,vacuum,getCrop(map.attributes),registry,now),null);
});
test("missing or foreign devices cannot be paired through legacy attributes",()=>{
  const {map,vacuum}=fixture();
  map.attributes.device_mac=vacuum.attributes.device_mac="02:00:00:00:00:01";
  for (const id of [null,undefined,"","d".repeat(32),"bad"]){
    const rows={...registry,"vacuum.fixture":{device_id:id}};
    assert.equal(liveDot(map,vacuum,getCrop(map.attributes),rows,now),null);
  }
  assert.equal(liveDot(map,vacuum,getCrop(map.attributes),undefined,now),null);
  assert.equal(liveDot(map,vacuum,getCrop(map.attributes),{},now),null);
});
test("only matching local HA image proxy accepted",()=>{
  const {map}=fixture();
  assert.match(imageUrl(map,"image.fixture"),/^\/api\/image_proxy\/image\.fixture\?token=fixture&v=/);
  for(const url of ["https://example.com/image.png","//example.com/test","/local/private.png",
                    "/api/image_proxy/image.other?token=x","/api/image_proxy/image.fixture/other"]){
    map.attributes.entity_picture=url;
    assert.equal(imageUrl(map,"image.fixture"),null);
  }
});

test("candidate room legend is bounded and explicitly unverified",()=>{
  const a={source:"native_archive",snapshot_only:true,active_map_verified:false,
    calibrated_navigation_image:false,candidate_interiors_only:true,room_masks_verified:false,
    candidate_rooms:[{room_id:10,area_m2:12.3,color:"#0072b2"},
                     {room_id:11,area_m2:8.1,color:"#e69f00"}],
    unassigned_area_m2:3.0};
  assert.deepEqual(roomLegend(a),{rooms:[{id:10,area:12.3,color:"#0072b2"},
    {id:11,area:8.1,color:"#e69f00"}],unassigned:3.0});
  assert.equal(roomLegend({...a,room_masks_verified:true}),null);
  assert.equal(roomLegend({...a,candidate_rooms:[...a.candidate_rooms,a.candidate_rooms[0]]}),null);
  assert.equal(roomLegend({...a,candidate_rooms:[{room_id:10,area_m2:NaN,color:"#0072b2"}]}),null);
  assert.equal(roomLegend({...a,candidate_rooms:[{room_id:10,area_m2:1,color:"url(https://example.com)"}]}),null);
});
test("same archive timestamp refreshes image after a preview variant changes",()=>{
  const {map}=fixture();
  map.attributes.preview_revision="a".repeat(64);
  const a=imageUrl(map,"image.fixture");
  map.attributes.preview_revision="b".repeat(64);
  assert.notEqual(a,imageUrl(map,"image.fixture"));
});

test("refresh status is separate from capture time and cannot make an archive live",()=>{
  const a={source:"native_archive",refresh_last_result:"not_ready",
    refresh_last_finished_at:"2026-12-06T12:00:00+00:00",refresh_matches_preview:false};
  assert.match(refreshText(a),/Skipped.*displayed archive may be older/);
  assert.match(refreshText({...a,refresh_last_result:"published"}),/not the displayed preview/);
  assert.doesNotMatch(refreshText({...a,refresh_last_result:"published",refresh_matches_preview:true}),/not the displayed/);
  assert.equal(refreshText({...a,refresh_last_result:"__proto__"}),null);
  assert.equal(refreshText({...a,refresh_last_result:"arbitrary"}),null);
  assert.equal(refreshText({...a,refresh_last_finished_at:"not a date"}),null);
  assert.equal(refreshText({...a,source:"native_live"}),null);
  const {map,vacuum}=fixture();
  Object.assign(map.attributes,a,{snapshot_only:true,active_map_verified:false});
  assert.equal(liveDot(map,vacuum,getCrop(map.attributes),registry,now),null);
});

test("operations require inspection and confirmation; no command on state updates", async () => {
  const vm = require("node:vm");
  const source = require("node:fs").readFileSync(require.resolve("../www/viomi-native-map-card.js"), "utf8");
  const defined = {};
  const elements = [];
  const calls = [];
  let approved = false;
  const context = {
    HTMLElement: class { replaceChildren() {} },
    customElements: { get: key => defined[key], define: (k,v) => { defined[k] = v; } },
    window: {confirm: () => approved},
    document: {createElement() {
      const o = {style:{},append(){},setAttribute(){}};
      elements.push(o);
      return o;
    }}
  };
  vm.runInNewContext(source, context);
  const c = new defined["viomi-operations"]();
  c.setConfig({entity:"vacuum.test"});
  const hass = {language:"pl",callWS: async m => {
    calls.push(m);
    return m.action === "inspect" ? {active:"ground", dock:"ground", rooms:[11],
      map_id:1, targets:["upper"],ticket:"one"} : {acknowledged:[11]};
  }};
  c.hass = hass;
  c.hass = hass;
  assert.equal(calls.length, 0);
  await c.run("inspect");
  const find = t => elements.filter(el => el.textContent === t).at(-1);
  const clean = find("Sprzątaj wybrane pokoje");
  assert.ok(clean.disabled);
  find("#11").onclick();
  assert.ok(!clean.disabled);
  await clean.onclick();
  await find("Wczytaj upper").onclick();
  assert.equal(calls.length, 1);
  approved = true;
  await clean.onclick();
  assert.equal(calls[1].action, "clean");
  assert.deepEqual([...calls[1].rooms], [11]);
  assert.equal(calls[1].ticket, "one");
  assert.equal(c.proof, null);
});
