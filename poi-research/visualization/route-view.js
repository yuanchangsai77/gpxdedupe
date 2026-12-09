/* Local research overlay. Source data, selected route exports and APIs stay unchanged. */
(() => {
  const panel=document.querySelector('#route-panel');
  const style=document.createElement('style');style.textContent=`
  #route-panel{border:1px solid #c6d7db;padding:10px;margin-top:14px;background:#f7fbfc;border-radius:8px}
  #route-panel h2{margin-top:4px}#route-panel input[type=search]{box-sizing:border-box;width:100%;padding:7px}
  #route-list{max-height:200px;overflow:auto}#route-list button{text-align:left;width:96%;background:white;border:1px solid #d5dfe3;border-radius:4px;font-size:12px}
  #route-details{font-size:12px;line-height:1.7}#route-details button{margin:2px;font-size:12px}
  #route-details details{border-top:1px solid #d5dfe3;margin-top:7px}#route-details summary{cursor:pointer}
  .route-badge{background:#e7eef1;padding:2px 4px;border-radius:3px}.route-warn{color:#946013}.route-ok{color:#14796f}
  `;document.head.append(style);
  panel.innerHTML=`<h2>最终入选路线 · 成都</h2>
    <label><input id="routes-visible" type="checkbox" checked>叠加最终路线（重绘紫色 / 原始蓝色）</label>
    <label><input id="route-poi-visible" type="checkbox" checked>显示下方筛选的全部地点</label>
    <input id="route-search" type="search" placeholder="搜索业务编号、内部编号或主要地点" aria-label="搜索最终路线">
    <select id="route-kind" aria-label="路线表达"><option value="ALL">全部路线表达</option><option value="rebuilt">高密度重绘</option><option value="original">保留原始轨迹</option></select>
    <select id="route-scope" aria-label="POI研究覆盖"><option value="ALL">全部 POI 研究覆盖</option><option value="INSIDE">完整位于研究框内</option><option value="PARTIAL">部分位于研究框内</option><option value="OUTSIDE">研究框外，尚无覆盖判断</option></select>
    <select id="route-relation" aria-label="地点关系"><option value="ALL">全部地点关联情况</option><option value="main">有主要地点证据</option><option value="endpoint">有起终点地点证据</option><option value="passage">有实际途经证据</option><option value="none">尚无轨迹支持的关系</option><option value="nearby">有点位邻近候选</option><option value="rebuilt">有仅重绘经过候选</option></select>
    <button id="route-fit">显示全部筛选路线</button><button id="route-clear">取消选线</button>
    <div id="route-stats">正在加载本地路线…</div><div id="route-list"></div><button id="route-more" hidden>再显示 75 条</button>
    <div id="route-details">点击路线或列表，查看三类关系及判断证据。</div>
    <p class="muted"><small>证据来自规则判定，尚未人工核验。点位邻近不算实际途经；框外缺数据不等于没有地点。路线只在本地加载。</small></p>`;
  window.ROUTE_DETAILS=window.ROUTE_DETAILS||{};
  let overview=null,placeIndex=null,chosen=null,currentData=null,visible=[],limit=75,request=0;
  const overviewLayer=L.layerGroup().addTo(map),selectedLayer=L.layerGroup().addTo(map),placesLayer=L.layerGroup().addTo(map),loaders=new Map();
  const get=id=>document.getElementById(id),relNames={MAIN_PLACE:'主要所在地点',START_PLACE:'起点地点',END_PLACE:'终点地点',PASS_THROUGH:'实际途经地点',NEARBY_CANDIDATE:'邻近候选（不算途经）'};
  const statusNames={TRACE_SUPPORTED:'原始轨迹支持 · 待核验',REBUILT_ONLY:'仅重绘几何支持',CURRENT_GEOMETRY_ONLY:'缺原始轨迹核验',PROXIMITY_ONLY:'仅距离邻近'};
  const scopeNames={INSIDE:'框内',PARTIAL:'部分框内',OUTSIDE:'框外待补数据'};
  function load(file){if(loaders.has(file))return loaders.get(file);const promise=new Promise((resolve,reject)=>{const s=document.createElement('script');s.src=file;s.onload=()=>{s.remove();resolve()};s.onerror=()=>{s.remove();loaders.delete(file);reject(new Error('本地文件读取失败：'+file))};document.body.append(s)});loaders.set(file,promise);return promise}
  function poiVisibility(){if(get('route-poi-visible').checked||get('region').value!=='chengdu'){if(!map.hasLayer(layers))layers.addTo(map)}else map.removeLayer(layers)}
  function passes(p){
    const q=get('route-search').value.trim().toLocaleLowerCase(),kind=get('route-kind').value,scope=get('route-scope').value,rel=get('route-relation').value;
    if(q&&!`${p.routeid} ${p.route_id} ${p.main_place_summary}`.toLocaleLowerCase().includes(q))return false;
    if(kind!=='ALL'&&p.geometry_kind!==kind)return false;if(scope!=='ALL'&&p.poi_coverage!==scope)return false;
    return rel==='ALL'||rel==='main'&&p.has_main||rel==='endpoint'&&p.has_endpoint||rel==='passage'&&p.has_passage||rel==='none'&&!p.trace_supported_relations||rel==='nearby'&&p.nearby_candidates>0||rel==='rebuilt'&&p.rebuilt_only_relations>0;
  }
  function fit(){if(!visible.length)return;map.fitBounds(L.geoJSON({type:'FeatureCollection',features:visible}).getBounds(),{padding:[20,20]})}
  function list(){get('route-list').innerHTML=visible.slice(0,limit).map(f=>{const p=f.properties;return `<button data-route="${p.route_id}"><b>${esc(p.routeid)}</b> · ${p.geometry_kind==='rebuilt'?'重绘':'原始'} · ${scopeNames[p.poi_coverage]}<br>${esc(p.main_place_summary)} · ${(p.length_m/1000).toFixed(1)} km</button>`}).join('');get('route-more').hidden=visible.length<=limit}
  function renderRoutes(){
    overviewLayer.clearLayers();poiVisibility();const active=get('region').value==='chengdu';
    panel.querySelectorAll('select,input,button').forEach(el=>el.disabled=!active);
    if(!active){get('route-stats').textContent='最终路线验证当前仅提供成都；切回成都可继续查看。';selectedLayer.clearLayers();placesLayer.clearLayers();get('route-list').innerHTML='';get('route-more').hidden=true;get('route-details').textContent='请切回成都查看路线证据。';return}
    if(!overview)return;
    visible=overview.features.filter(f=>passes(f.properties));
    get('route-stats').textContent=`最终入选 ${overview.features.length.toLocaleString()} 条；当前筛选 ${visible.length.toLocaleString()} 条。`;
    if(chosen&&!visible.some(f=>f.properties.route_id===chosen)){clearSelection()}
    if(get('routes-visible').checked){
      L.geoJSON({type:'FeatureCollection',features:visible},{renderer,style:f=>({color:f.properties.geometry_kind==='rebuilt'?'#62469b':'#087eaf',weight:2,opacity:.46}),onEachFeature:(f,l)=>{l.on('click',()=>select(f.properties.route_id));l.bindTooltip(`${esc(f.properties.routeid)} · ${f.properties.geometry_kind==='rebuilt'?'重绘':'原始'}`)}}).addTo(overviewLayer)
    }
    list();if(currentData)showSelected(false);
  }
  function clearSelection(){request++;chosen=null;currentData=null;selectedLayer.clearLayers();placesLayer.clearLayers();get('route-details').textContent='点击路线或列表，查看三类关系及判断证据。'}
  function focusPlace(id){
    placesLayer.clearLayers();if(!placeIndex?.has(id))return;const f=placeIndex.get(id);
    L.geoJSON(f,{renderer,style:{color:'#cc493d',weight:4,fillOpacity:.18},pointToLayer:(f,ll)=>L.circleMarker(ll,{radius:8,color:'#cc493d',fillOpacity:.6}),onEachFeature:(f,l)=>l.bindPopup(`<b>${esc(f.properties.name)}</b><br>${esc(sourceNames[f.properties.source])}<br>${esc(f.properties.source_license)}`)}).addTo(placesLayer);
  }
  function evidence(m){
    if(m.relation==='NEARBY_CANDIDATE')return `与轨迹最短距离 ${m.distance_m} 米；仅供核验，不能证明进入、到达或登顶。`;
    let s=`当前路线：关联长度 ${m.inside_m.toFixed(0)} 米，占 ${(m.fraction*100).toFixed(1)}%；最长连续 ${m.continuous_m.toFixed(0)} 米。`;
    if(m.relation==='START_PLACE')s+=` 起点窗口内支持 ${m.start_support_m.toFixed(0)} 米。`;
    if(m.relation==='END_PLACE')s+=` 终点窗口内支持 ${m.end_support_m.toFixed(0)} 米。`;
    if(m.original_evidence)s+=` 原始轨迹：${m.original_evidence.inside_m.toFixed(0)} 米，占 ${(m.original_evidence.fraction*100).toFixed(1)}%。`;
    if(m.geometry_type.includes('Line'))s+=' 线关系使用 20 米容差及方向核对；平行路径仍需人工核验。';
    if(!m.geometry_complete_in_study)s+=' 地点几何延伸至研究框外，地点覆盖资料可能不完整。';return s;
  }
  function showSelected(fitRoute){
    if(!currentData)return;selectedLayer.clearLayers();placesLayer.clearLayers();const d=currentData,a=d.analysis;
    const layer=L.geoJSON(d.route,{renderer,style:{color:'#ed7b15',weight:5,opacity:1}}).addTo(selectedLayer);
    const parts=d.route.geometry.coordinates,first=parts[0][0],last=parts[parts.length-1].at(-1);
    L.circleMarker([first[1],first[0]],{radius:7,color:'#168058',fillOpacity:1}).bindTooltip('整条路线起点').addTo(selectedLayer);
    L.circleMarker([last[1],last[0]],{radius:5,color:'#d2463d',fillOpacity:1}).bindTooltip('整条路线终点').addTo(selectedLayer);
    if(fitRoute)map.fitBounds(layer.getBounds(),{padding:[30,30]});
    const groups=['MAIN_PLACE','START_PLACE','END_PLACE','PASS_THROUGH','NEARBY_CANDIDATE'];
    let html=`<h2>${esc(a.routeid)}</h2><p>内部编号 ${a.route_id} · ${a.geometry_kind==='rebuilt'?'重绘':'保留原始'} · ${(a.length_m/1000).toFixed(2)} km<br>${esc(a.selection_reason)}<br>POI 覆盖：${scopeNames[a.poi_coverage]}<br>原始轨迹来源核对：${a.original_evidence_verified?'摘要一致':'未取得一致证据'}</p>`;
    if(a.poi_coverage!=='INSIDE')html+='<p class="route-warn">研究框外尚未补齐 POI；不能把缺少关系解释成路线没有地点。</p>';
    if(a.original_excluded_gap_m>0)html+=`<p class="route-warn">原始轨迹中 ${a.original_excluded_gap_m.toFixed(0)} 米的大间隔未用于地点证据。</p>`;
    groups.forEach(rel=>{
      const matches=a.matches.filter(m=>m.relation===rel);html+=`<details ${rel==='MAIN_PLACE'?'open':''}><summary><b>${relNames[rel]}</b> · ${matches.length} 条来源证据</summary>`;
      if(!matches.length)html+='<p>证据不足，暂不赋予此关系。</p>';
      matches.forEach(m=>{html+=`<p><button data-place="${esc(m.entity_id)}">${esc(m.name)}</button><br><span class="route-badge ${m.evidence_status==='TRACE_SUPPORTED'?'route-ok':'route-warn'}">${statusNames[m.evidence_status]}</span><br>${esc(evidence(m))}<br>${esc(sourceNames[m.source])} · ${esc(m.geometry_type)} · ${esc(m.source_version)}<br>${esc(m.source_license)}</p>`});html+='</details>';
    });
    html+='<p class="muted">同名多来源证据分别保留，不代表多个真实地点。支持等级不是准确率；尚未生成人工确认标签或正式路线名称。</p>';
    get('route-details').innerHTML=html;
    const primary=a.matches.find(m=>m.relation==='MAIN_PLACE'&&m.evidence_status==='TRACE_SUPPORTED');if(primary)focusPlace(primary.entity_id);
  }
  async function select(id){
    if(get('region').value!=='chengdu')return;const f=overview.features.find(f=>f.properties.route_id===Number(id));if(!f)return;
    const token=++request;chosen=Number(id);get('route-details').textContent='正在读取完整路线及判定证据…';
    try{await Promise.all([load(`routes_chengdu_detail${f.properties.detail_chunk}.js`),load('routes_chengdu_places.js')]);
      if(token!==request||get('region').value!=='chengdu')return;
      if(!placeIndex)placeIndex=new Map(window.ROUTE_PLACES.features.map(f=>[f.properties.entity_id,f]));
      currentData=window.ROUTE_DETAILS[f.properties.detail_chunk][String(id)];showSelected(true);
    }catch(e){if(token===request)get('route-details').textContent=e.message}
  }
  panel.addEventListener('change',()=>{limit=75;renderRoutes()});
  let timer;get('route-search').addEventListener('input',()=>{clearTimeout(timer);timer=setTimeout(()=>{limit=75;renderRoutes()},200)});
  get('route-fit').onclick=fit;get('route-clear').onclick=clearSelection;get('route-more').onclick=()=>{limit+=75;list()};
  panel.addEventListener('click',e=>{const r=e.target.closest('[data-route]'),p=e.target.closest('[data-place]');if(r)select(r.dataset.route);if(p)focusPlace(p.dataset.place)});
  window.routeRegionChanged=()=>{if(get('region').value!=='chengdu'){clearSelection()}renderRoutes()};
  window.routeApplyPoiVisibility=poiVisibility;
  load('routes_chengdu.js').then(()=>{overview=window.ROUTE_OVERVIEW;renderRoutes()}).catch(e=>get('route-stats').textContent=e.message);
})();
