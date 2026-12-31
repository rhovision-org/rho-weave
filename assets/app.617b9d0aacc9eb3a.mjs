import { PolicySession } from './policy-runtime.8439b006781ef8fb.mjs';
const $ = id => globalThis.document?.getElementById(id);
export const actionLabel = action => action.replace(/_a$/, "").replaceAll("_", " ");
const elements = Object.fromEntries(["cases","case-title","rank","scenario-copy","tickets","trace","step","play","reset","verdict","explanation","states","edges","beliefs","artifacts","source-pin"].map(id=>[id,$(id)]));
const cases = {
  lost:{title:"Reply lost after ticket one",copy:"The first issuance committed. Its reply is gone. The current observation contains one issued ticket and two held tickets."},
  cold:{title:"Start with all seats free",copy:"The observed actor has no issued or held tickets. The checked policy determines the next allowed action."},
  blind:{title:"Counts are not observable",copy:"Several actor states are indistinguishable. Their legal actions differ, so the compiler cannot choose one action guaranteed to work."},
  denied:{title:"Manager capability supplied",copy:"This is the separate recorded native Rholo case. The manager's capability cannot execute the clerk's action. The controller returned DEFER."}
};
let data, policyBytes, session=null, mode="lost", at=0, timer=null, epoch=0, busy=true;
const state = label => {
  const match=/^held_a=(\d+),issued_a=(\d+)$/.exec(label);
  if(!match)throw Error("Unexpected observation encoding");
  return {held:Number(match[1]),issued:Number(match[2])};
};
function renderTickets(counts){
  elements.tickets.replaceChildren();
  for(let i=1;i<=3;i++){
    const ticket=document.createElement("div"), n=document.createElement("b"), label=document.createElement("span");
    const kind=!counts?"unknown":i<=counts.issued?"issued":i<=counts.issued+counts.held?"held":"free";
    ticket.className="ticket "+kind;n.textContent=String(i).padStart(2,"0");label.textContent=kind;ticket.append(n,label);elements.tickets.append(ticket);
  }
}
function addEvent(title,detail,kind="current"){
  const item=document.createElement("div"), strong=document.createElement("strong");
  item.className="event "+kind;strong.textContent=title;item.append(strong,document.createTextNode(detail));elements.trace.append(item);
}
function showVerdict(title,detail,stop=false){
  elements.verdict.textContent=title;elements.explanation.textContent=detail;elements.verdict.classList.toggle("stop",stop);
}
function stopPlay(){if(timer!==null){clearTimeout(timer);timer=null}elements.play.textContent="Play trace"}
function controls(){
  elements.step.disabled=busy||!session||session.done||at>=data?.cases?.[mode]?.steps?.length;
  elements.play.disabled=elements.step.disabled;
  elements.reset.disabled=busy||!data;
}
async function select(next){
  const run=++epoch;stopPlay();mode=next;at=0;session=null;busy=true;controls();
  elements.cases.querySelectorAll("button").forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.case===mode)));
  elements["case-title"].textContent=cases[mode].title;elements["scenario-copy"].textContent=cases[mode].copy;
  elements.trace.replaceChildren();elements.rank.textContent="—";renderTickets(null);
  elements.states.textContent=data.states;elements.edges.textContent=data.transitions;elements.beliefs.textContent=data.beliefs;
  if(mode==="blind"){
    elements.beliefs.textContent=data.blindBeliefs;showVerdict(data.blindStatus,"The checked certificate has no winning initial policy. No controller was generated.",true);addEvent("NO_POLICY","Blind finite model","stop");
  }else if(mode==="denied"){
    showVerdict("DEFER","Recorded native outcome. This browser does not invoke an actor or test a capability.",true);addEvent("Recorded native result","Manager capability · revision 0","stop");
    renderTickets({issued:0,held:0});
  }else{
    const story=data.cases[mode];showVerdict("Verifying…","Checking the policy bytes before replay.");
    try{
      const checked=await PolicySession.fromVerifiedBytes(policyBytes,story.initial,data.modelHash,data.files.policy.sha256);
      if(run!==epoch)return;
      session=checked;renderTickets(state(story.initial));elements.rank.textContent="Rank "+story.rank;
      showVerdict("WIN","A checked policy exists for this observation. Rank bounds the remaining modeled decisions.");
      addEvent("Initial observation",story.initial);
    }catch(err){if(run!==epoch)return;fail(err)}
  }
  if(run===epoch){busy=false;controls()}
}
function fail(err){stopPlay();session=null;showVerdict("REFUSED",String(err?.message||err),true);controls()}
function advance(){
  if(!session||session.done)return;
  try{
    const next=data.cases[mode].steps[at];
    if(!next||!session.allowed().includes(next.action))throw Error("Policy and walkthrough disagree");
    session.step(next.action,next.observation);at++;
    renderTickets(state(next.observation));elements.rank.textContent="Rank "+next.rank;
    addEvent(actionLabel(next.action),next.observation);
    if(session.done){
      if(at!==data.cases[mode].steps.length||next.rank!==0)throw Error("Unexpected terminal policy state");
      showVerdict("DONE","The local policy reached its modeled goal. Actual actor replies and revisions remain the native controller's responsibility.");stopPlay();
    }else showVerdict("WIN","Observed successor admitted. The checked rank strictly decreases.");
  }catch(err){fail(err)}
  controls();
}
function play(){
  if(timer!==null){stopPlay();return}
  elements.play.textContent="Pause";
  const tick=()=>{timer=null;advance();if(session&&!session.done){elements.play.textContent="Pause";timer=setTimeout(tick,900)}else stopPlay()};
  timer=setTimeout(tick,250);
}
async function bootstrap(){
  try{
    const response=await fetch(new URL("./walkthrough.3c3545d809977a1a.json",import.meta.url));if(!response.ok)throw Error("Walkthrough unavailable");
    data=await response.json();
    const p=await fetch(new URL("./"+data.files.policy.file,import.meta.url));if(!p.ok)throw Error("Policy unavailable");
    policyBytes=new Uint8Array(await p.arrayBuffer());
    const labels={machine:"Pinned machine manifest",objective:"Recovery objective",model:"Finite model",certificate:"Checked certificate",policy:"Portable policy",controller:"Rholang controller",blindModel:"Blind model",blindCertificate:"NO_POLICY certificate"};
    elements.artifacts.replaceChildren();
    for(const [key,label] of Object.entries(labels)){
      const f=data.files[key], row=document.createElement("div"),a=document.createElement("a"),small=document.createElement("small");
      row.className="artifact-row";a.href=new URL("./"+f.file,import.meta.url);a.textContent=label;a.download=f.file;small.textContent=f.sha256.slice(0,12)+"…";small.title=f.sha256;row.append(a,small);elements.artifacts.append(row);
    }
    elements["source-pin"].textContent="Forge pin "+data.forgeCommit+" · canonical model "+data.modelHash+" · browser verification uses this release's expected policy digest, not an external authentication service.";
    elements.cases.addEventListener("click", e=>{const b=e.target.closest("button[data-case]");if(b)void select(b.dataset.case)});
    elements.step.addEventListener("click",()=>{stopPlay();advance()});elements.play.addEventListener("click",play);elements.reset.addEventListener("click",()=>void select(mode));
    await select("lost");
  }catch(err){busy=false;fail(err)}
}
if(typeof document !== "undefined")void bootstrap();
