import { chromium } from 'playwright';
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { fileURLToPath } from 'node:url';
const root=fileURLToPath(new URL('../',import.meta.url));
const server=spawn('python3',['-u','-m','http.server','0','--bind','127.0.0.1','--directory',root],{stdio:['ignore','pipe','ignore']});
let browser;
try {
  const [line]=await once(server.stdout,'data',{signal:AbortSignal.timeout(5000)});
  const port=/port (\d+)/.exec(line)[1];
  browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH,args:['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader']});
  const page=await browser.newPage({viewport:{width:768,height:768},reducedMotion:'reduce'});
  await page.goto(`http://127.0.0.1:${port}/companion/`);
  await page.addStyleTag({content:'html,body,.companion-home {background:transparent!important} .companion-header{display:none} .companion-home{display:block} .companion-stage{height:100%}'});
  await page.waitForFunction(()=>document.querySelector('[data-render=live] canvas')?.height===768);
  await page.screenshot({path:process.argv[2],omitBackground:true});
} finally {await browser?.close(); server.kill();}
