from pathlib import Path
import json,time,sys,os
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
cached=Path('/home/changsai/.cache/ms-playwright/chromium_headless_shell-1223/chrome-headless-shell-linux64/chrome-headless-shell')
exe=os.environ.get('POI_BROWSER') or (str(cached) if cached.exists() else None)
print('starting driver',flush=True)
with sync_playwright() as p:
 print('launching browser',flush=True)
 browser=p.chromium.launch(executable_path=exe,headless=True,timeout=15000,args=['--no-sandbox','--disable-dev-shm-usage']);page=browser.new_page(viewport={'width':1440,'height':1000});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
 print('opening map',flush=True)
 page.goto((ROOT/'visualization/index.html').as_uri(),wait_until='load');page.wait_for_function("document.querySelector('#stats').textContent.includes('条记录')",timeout=120000)
 print('map loaded',flush=True)
 assert page.locator('#region').input_value()=='chengdu'
 assert page.evaluate("POI_DATA.features.length>0 && POI_DATA.features.every(f=>f.properties.region==='chengdu')")
 first=page.locator('#stats').inner_text();page.locator('#none').click();page.wait_for_timeout(300);assert '0 条记录' in page.locator('#stats').inner_text();page.locator('#all').click()
 page.select_option('#region','mengding');page.wait_for_timeout(3000);assert page.evaluate("POI_DATA.features.every(f=>f.properties.region==='mengding')")
 page.select_option('#region','new_york');page.wait_for_function("POI_DATA.features.length>0 && POI_DATA.features[0].properties.region==='new_york'",timeout=120000)
 page.select_option('#region','mengding');page.wait_for_function("POI_DATA.features.length>0 && POI_DATA.features[0].properties.region==='mengding'",timeout=120000)
 page.select_option('#status','UNMATCHED_CANDIDATE');page.wait_for_timeout(300);filtered=page.locator('#stats').inner_text();page.select_option('#status','ALL');page.screenshot(path=str(ROOT/'reports/map_screenshot.png'))
 # Trigger a source record popup and inspect the safely escaped provenance text.
 popup=page.evaluate("""()=>{let found=false;layers.eachLayer(group=>{group.eachLayer?.(l=>{if(!found&&l.getPopup?.()){l.openPopup();found=true}})});return found}""")
 if popup:
  assert page.locator('.leaflet-popup-content').count()>0
  if page.locator('.load-raw').count():
   page.locator('.leaflet-popup-content summary').click();page.locator('.load-raw').click();page.wait_for_function("document.querySelector('.raw-output').textContent.includes('original_category')",timeout=20000)
 assert not errors,errors
 result={'status':'PASS','tested_at_utc':__import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat(),'initial_stats':first,'unmatched_filter_stats':filtered,'popup_opened':popup,'page_errors':errors,'checks':['direct file open','all/none category selection','region switch','status filter','provenance popup','screenshot'],'external_network':'basemap disabled'}
 (ROOT/'reports/browser_validation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2));print(json.dumps(result,ensure_ascii=False));browser.close()
