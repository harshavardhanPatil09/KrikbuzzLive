const {randomUUID}=require("node:crypto");

module.exports=async function check(page,width,assert){
  const button=name=>page.getByRole("button",{name,exact:true});
  const link=name=>page.getByRole("link",{name,exact:true});
  const live=()=>page.locator("[data-live=true]").waitFor();
  const capture=async name=>{
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    await page.screenshot({path:".next/"+name+width+".png"});
  };
  await page.locator("match-wicket svg").waitFor();
  await capture("match");
  const bat=page.getByRole("tab",{name:"Batting"});
  await bat.focus();
  await page.keyboard.press("ArrowRight");
  assert(await page.getByRole("tab",{name:"Bowling"}).evaluate(el=>el===document.activeElement&&getComputedStyle(el).outlineStyle!=="none"));
  await page.keyboard.press("ArrowLeft");
  await page.locator("#players tbody tr").first().waitFor();
  await button("Pause feed").click();
  await button("Resume").or(page.getByRole("button",{name:/new$/})).first().click();
  await link("Open match centre").click();
  await page.waitForURL("**/matches/demo");await live();
  assert(await page.locator('[role=status][data-live]').count()===1);
  if(width===768){
    await page.evaluate(()=>{window.originalNow=Date.now;Date.now=()=>window.originalNow()+12000});
    await page.getByText("Updates delayed",{exact:true}).first().waitFor();
    await page.evaluate(()=>{Date.now=window.originalNow});
    await live();
    await button("Earlier balls").click();
    await page.locator("#feed").getByText(/Game .*Innings/).first().waitFor();
    console.log("Stale, recovery and previous innings passed");
  }
  if(width===375){
    const session=await page.context().newCDPSession(page);
    const {nodes}=await session.send("Accessibility.getFullAXTree");
    await session.detach();
    assert(nodes.some(n=>n.role.value==="status"&&n.properties?.some(p=>p.name==="live"&&p.value.value==="polite")));
    assert(nodes.some(n=>n.role.value==="textbox"&&n.name.value==="Question about recorded play"));
    const viewport=page.viewportSize();
    const input=page.getByLabel("Question about recorded play");
    await input.fill("What is the score?");
    await page.setViewportSize({width,height:360});
    await input.scrollIntoViewIfNeeded();
    const visible=el=>{
      const rect=el.getBoundingClientRect();
      return document.activeElement===el&&rect.top>=0&&rect.bottom<=innerHeight&&
        el.contains(document.elementFromPoint(rect.left+rect.width/2,rect.top+rect.height/2));
    };
    await page.waitForFunction(visible,await input.elementHandle());
    await page.keyboard.press("Tab");
    await page.waitForFunction(visible,await button("Ask").elementHandle());
    await page.setViewportSize(viewport);
    console.log("Chrome accessibility tree and short viewport Ask focus passed");
    await page.evaluate(()=>window.dispatchEvent(new Event("offline")));
    await page.locator("[data-live=false]").waitFor();await live();
    await page.route("**/api/matches/demo",r=>r.abort(),{times:1});
    await page.reload();
    await page.getByText(/Match unavailable/).waitFor();
    await live();
    console.log("Offline, failed snapshot and reconnect passed");
  }
  if(width===390||width===1280){
    const email=randomUUID()+"@example.org",pass=randomUUID();
    await button("Sign up").click();
    await page.getByLabel("Display name").fill("Supporter "+width);
    await page.getByLabel("Email").fill(email);
    await page.getByLabel(/^Password/).fill(pass);
    await button("Show").click();
    assert.equal(await page.locator("#password").getAttribute("type"),"text");
    await button("Hide").click();
    await button("Create account").click();await link("Profile").waitFor();await live();
    for(let i=0;i<3;i++){
      await page.getByRole("radio",{name:"6-10"}).check();
      await button("Submit prediction").click();
      await page.locator("#predict [role=status]").filter({hasText:/saved|closed/}).or(page.getByText(/Your pick is/)).first().waitFor();
      if(await page.getByText(/Your pick is|Prediction saved/).count())break;
    }
    await link("Profile").click();await page.locator(".history").first().waitFor();
    await link("Back to match").click();await live();
    const chat=page.getByRole("region",{name:"Fan chat"});
    const send=async t=>{
      await chat.getByLabel("Chat message").fill(t);
      await chat.getByRole("button",{name:"Send",exact:true}).click();
    };
    for(const [t,expected] of [["Match day","Sent"],["blocked fixture","Message rejected"],["unavailable","Delivery unconfirmed"],["<strong>Four</strong>","<strong>Four</strong>"],["Nice bowling","Nice bowling"]]){
      await send(t);await chat.getByText(expected,{exact:expected!=="Message rejected"&&expected!=="Delivery unconfirmed"}).first().waitFor();
    }
    await send("sixth");await chat.getByRole("button",{name:/Wait/}).waitFor();
    assert.equal(await chat.locator(".bubble strong").count(),0);
    await capture("fan");
    await button("Sign out").click();
    async function login(user,password){
      await link("Sign in").click();await page.getByLabel("Email").fill(user);
      await page.getByLabel(/^Password/).fill(password);
      await button("Sign in").click();await link("Profile").waitFor();
    }
    await login(email,pass);
    assert.equal(await link("Admin").count(),0);
    await button("Sign out").click();
    await login(process.env.KRIK_TEST_USER,process.env.KRIK_TEST_PASS);
    await link("Admin").click();await button("Simulate one delivery").click();
    await page.getByText(/committed/).waitFor();
    await button("Sign out").click();await live();
    console.log("Auth, prediction, profile, chat, moderation, quotas, admin passed",width);
  }
  console.log("Keyboard, focus, navigation, announcements and width passed",width);
};
