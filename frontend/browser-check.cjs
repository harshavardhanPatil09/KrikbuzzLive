// Test only. Serve the built application and proxy to the local isolated API.
const {chromium}=require('playwright-core');
const next=require('next');
const http=require('node:http');
const net=require('node:net');
const assert=require('node:assert/strict');
async function check(){
  const app=next({dev:false,dir:process.cwd()});
  await app.prepare();
  const handle=app.getRequestHandler();
  const api={host:'127.0.0.1', port:8517};
  const server=http.createServer((req,res)=>{
    if(!req.url.startsWith('/api/'))return handle(req,res);
    req.pipe(http.request({...api,path:req.url,method:req.method,headers:req.headers},stream=>{
      res.writeHead(stream.statusCode,stream.headers);
      stream.pipe(res);
    }));
  });
  server.on('upgrade',(req,socket,head)=>{
    const upstream=net.connect(api,()=>{
      upstream.write('GET '+req.url+' HTTP/1.1\r\n');
      for(const [key,value] of Object.entries(req.headers))upstream.write(key+': '+value+'\r\n');
      upstream.write('\r\n');
      upstream.write(head);
      upstream.pipe(socket).pipe(upstream);
    });
    socket.on('error',()=>upstream.destroy());
    upstream.on('error',()=>socket.destroy());
    socket.on('close',()=>upstream.destroy());
  });
  await new Promise(ok=>server.listen(3117,'127.0.0.1',ok));
  const browser=await chromium.launch({channel:'chrome',headless:true});
  try{
    for(const width of [320,390,1280]){
      const page=await browser.newPage({viewport:{width,height:850}});
      page.setDefaultTimeout(12000);
      await page.goto('http://127.0.0.1:3117');
      await page.locator('[data-live=true]').waitFor();
      await page.locator('.row').first().waitFor();
      const before=await page.locator('.row').first().innerText();
      await page.waitForFunction(text=>document.querySelector('.row')?.innerText!==text,before);
      assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      console.log(width,await page.locator('h1').innerText(),await page.locator('.score').innerText());
      if(process.env.KRIK_FAN_TEST){
        const secret=require("node:crypto").randomUUID();
        await page.getByRole("button",{name:"Sign up"}).click();
        await page.getByLabel("Display name").fill("Viewer "+width);
        await page.getByLabel("Email").fill(require("node:crypto").randomUUID()+"@example.org");
        await page.getByLabel("Password").fill(secret);
        await page.getByRole("button",{name:"Create account"}).click();
        await page.getByRole("button",{name:"6-10"}).click();
        await page.getByRole("button",{name:"Submit prediction"}).click();
        await page.getByText(/Your pick is 6-10/).waitFor();
        assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      }
      await page.screenshot({path:'.next/live'+width+'.png'});
      await page.close();
    }
  }finally{await browser.close();server.close();await app.close()}
}
check().then(()=>process.exit(0)).catch(err=>{console.error(err);process.exit(1)});
