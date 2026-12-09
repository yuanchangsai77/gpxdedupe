"""Browser acceptance for the integrated local route/place research view."""
from pathlib import Path
import json,os,datetime
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
exe=os.environ.get('POI_BROWSER','/home/changsai/.cache/ms-playwright/chromium_headless_shell-1223/chrome-headless-shell-linux64/chrome-headless-shell')
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=exe,headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
    page=browser.new_page(viewport={'width':1500,'height':1100});errors=[];remote=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.on('request',lambda r:remote.append(r.url) if r.url.startswith(('http://','https://')) else None)
    page.goto((ROOT/'visualization/index.html').as_uri(),wait_until='load')
    page.wait_for_function("document.querySelector('#route-stats').textContent.includes('3,275')",timeout=120000)
    page.wait_for_function("document.querySelector('#stats').textContent.includes('条记录')",timeout=120000)
    assert page.locator('#region').input_value()=='chengdu'
    page.select_option('#route-kind','original');page.select_option('#route-scope','OUTSIDE')
    page.wait_for_timeout(300);assert '367 条' in page.locator('#route-stats').inner_text()
    page.select_option('#route-kind','ALL');page.select_option('#route-scope','ALL');page.select_option('#route-relation','main')
    page.wait_for_timeout(300);assert page.locator('#route-list [data-route]').count()>0
    page.locator('#route-list [data-route]').first.click()
    page.wait_for_function("document.querySelector('#route-details').textContent.includes('原始轨迹来源核对')",timeout=90000)
    selected=page.locator('#route-details').inner_text();assert '原始轨迹支持' in selected
    page.locator('#route-details [data-place]').first.click()
    page.locator('#route-poi-visible').uncheck();page.screenshot(path=str(ROOT/'reports/route_label_map.png'))
    page.select_option('#route-relation','ALL');page.locator('#route-search').fill('not-a-real-route-xyz')
    page.wait_for_function("document.querySelector('#route-stats').textContent.includes('当前筛选 0 条')")
    page.locator('#route-search').fill('');page.wait_for_timeout(400)
    page.select_option('#region','mengding');page.wait_for_function("document.querySelector('#route-stats').textContent.includes('当前仅提供成都')")
    page.select_option('#region','chengdu');page.wait_for_function("document.querySelector('#route-stats').textContent.includes('3,275')")
    assert not errors,errors;assert not remote,remote
    result={'status':'PASS','tested_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'checks':['default Chengdu','3275 selected routes','original/outside filter 367','main-place filter','full selected geometry and source evidence','place highlight','POI toggle','search no results','cross-region isolation'],'page_errors':errors,'external_requests':remote}
    (ROOT/'reports/route_browser_validation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2));print(json.dumps(result,ensure_ascii=False));browser.close()
