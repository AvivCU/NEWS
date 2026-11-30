"""Read-only browser diagnostics for public food registries. No raw data logged."""
import asyncio,json,re
from urllib.parse import urlsplit
from playwright.async_api import async_playwright
async def main():
    async with async_playwright() as p:
        browser=await p.chromium.launch(headless=True)
        page=await browser.new_page(locale="he-IL",accept_downloads=True)
        tasks=[]
        async def response(r):
            u=urlsplit(r.url)
            if u.hostname and u.hostname.endswith("health.gov.il") and r.request.resource_type in ("xhr","fetch"):
                try:
                    obj=await r.json()
                    def shape(x,depth=0):
                        if depth>3:return type(x).__name__
                        if isinstance(x,list):return {"length":len(x),"item":shape(x[0],depth+1) if x else None}
                        if isinstance(x,dict):return {k:shape(v,depth+1) for k,v in list(x.items())[:50]}
                        return type(x).__name__
                    body=r.request.post_data_json
                    # requests contain only nonpersonal empty/default filters
                    print(json.dumps({"endpoint":u.scheme+"://"+u.netloc+u.path,"query":u.query if len(u.query)<300 else "<omitted>","method":r.request.method,"request":body,"status":r.status,"response_shape":shape(obj)},ensure_ascii=False),flush=True)
                except Exception:
                    print(json.dumps({"endpoint":u.scheme+"://"+u.netloc+u.path,"status":r.status,"method":r.request.method}),flush=True)
        page.on("response",lambda r:tasks.append(asyncio.create_task(response(r))))
        await page.goto("https://registries.health.gov.il/",wait_until="domcontentloaded",timeout=45000)
        try:await page.get_by_text("יצרני מזון",exact=True).first.wait_for(timeout=30000)
        except Exception:pass
        print("ROOT_TITLE",await page.title(), "LINKS",await page.locator("a").evaluate_all("(a)=>a.map(x=>({text:x.innerText.trim(),href:x.getAttribute('href')})).filter(x=>x.text.includes('מזון'))"),flush=True)
        try:
            await page.get_by_text("יצרני מזון",exact=True).first.click(timeout=8000)
            await page.wait_for_timeout(3500)
        except Exception:
            await page.goto("https://registries.health.gov.il/FoodManufacturers",wait_until="domcontentloaded",timeout=30000)
            await page.wait_for_timeout(3500)
        print("PAGE",page.url,"controls",await page.locator("button,input,select,a").evaluate_all("(a)=>a.map(x=>({tag:x.tagName,text:(x.innerText||'').trim().slice(0,100),label:x.getAttribute('aria-label'),placeholder:x.getAttribute('placeholder')})).filter(x=>x.text||x.label||x.placeholder).slice(0,80)"),flush=True)
        for title in ("הורד רשימה זו","הורדת רשימה","הורדה"):
            el=page.get_by_text(title,exact=True).first
            if await el.count():
                try:
                    async with page.expect_download(timeout=18000) as event:await el.click(timeout=5000)
                    d=await event.value
                    print("DOWNLOAD",d.suggested_filename,flush=True)
                except Exception as e:print("DOWNLOAD_NOT_CAPTURED",type(e).__name__,flush=True)
                break
        await page.wait_for_timeout(2000)
        if tasks:await asyncio.gather(*tasks,return_exceptions=True)
        await browser.close()
if __name__=="__main__":asyncio.run(main())
