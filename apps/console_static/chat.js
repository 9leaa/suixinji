'use strict';
const $=s=>document.querySelector(s);
let account=null,rows=[],total=0,busy=false,polling=false;
const channel=typeof BroadcastChannel==='function'?new BroadcastChannel('sxj-account'):null;
if(channel)channel.onmessage=()=>location.reload();
async function api(path,body){
 const response=await fetch('/api/'+path,{method:body?'POST':'GET',headers:{'Content-Type':'application/json','X-Suixinji-Request':'console'},body:body?JSON.stringify(body):undefined,cache:'no-store'});
 const data=await response.json();
 if(response.status===401&&account){location.reload();throw Error('登录已过期，请重新登录')}
 if(!response.ok)throw Error(typeof data.detail==='string'?data.detail:'暂时无法完成操作，请稍后重试');
 return data;
}
function element(tag,text,cls){const node=document.createElement(tag);node.textContent=text;if(cls)node.className=cls;return node}
function render(){
 const fragment=document.createDocumentFragment();
 for(const row of [...rows].reverse()){
  const turn=element('article','','turn');turn.append(element('div','我','label question-label'),element('div',row.text,'bubble question'));
  if(row.answer)turn.append(element('div','随心记','label'),element('div',row.answer,'bubble answer'));
  if(row.status==='processing')turn.append(element('div','正在处理，请稍候…','pending'));
  if(row.status==='failed')turn.append(element('div','这条消息处理失败，请稍后重新发送。','pending failed'));
  fragment.append(turn);
 }
 document.body.classList.toggle('has-messages',rows.length>0);$('#messages').replaceChildren(fragment);$('#empty').hidden=rows.length>0;$('#older').hidden=rows.length>=total;
}
async function load(older=false){
 const data=await api('chat/messages?offset='+(older?rows.length:0));
 rows=older?[...rows,...data.items.filter(item=>!rows.some(r=>r.id===item.id))]:data.items;total=data.total;render();
}
async function connect(user){
 account=user;$('#login').hidden=true;$('#chat').hidden=false;$('#composer').hidden=false;$('#accountBtn').hidden=false;$('#adminLink').hidden=!user.is_admin;$('#accountName').textContent=user.username;
 if(user.is_admin&&new URLSearchParams(location.search).get('next')==='admin'){location.replace('/admin');return}
 await load();
 const commands=await api('chat/commands');
 $('#commandList').replaceChildren(...commands.map(command=>{const button=element('button',command.example);button.append(element('small',command.description));button.onclick=()=>{$('#text').value=command.example;$('#commands').close();$('#text').focus()};return button}));
 if(rows.length)$('#chat').scrollTo(0,$('#chat').scrollHeight);
}
$('#loginForm').onsubmit=async event=>{event.preventDefault();$('#loginSubmit').disabled=true;$('#loginError').textContent='';try{const user=await api('console/auth/login',{username:$('#username').value.trim(),password:$('#password').value});$('#password').value='';channel?.postMessage('changed');if(user.is_admin){location.replace('/admin');return}await connect(user)}catch(error){$('#loginError').textContent=error.message}finally{$('#loginSubmit').disabled=false}};
$('#sendForm').onsubmit=async event=>{
 event.preventDefault();const text=$('#text').value.trim();if(!text||busy)return;busy=true;$('#send').disabled=true;$('#notice').textContent='正在发送…';
 try{const result=await api('chat/messages',{text,mode:$('#mode').value});if($('#text').value.trim()===text)$('#text').value='';rows.unshift({id:result.id,text,answer:'',status:'processing'});total++;render();$('#chat').scrollTo(0,$('#chat').scrollHeight);$('#notice').textContent='已发送'}catch(error){$('#notice').textContent=error.message}finally{busy=false;$('#send').disabled=false}
};
$('#text').addEventListener('keydown',event=>{if(event.key==='Enter'&&!event.shiftKey&&!event.isComposing){event.preventDefault();$('#sendForm').requestSubmit()}});
function chooseMode(mode){
 $('#mode').value=mode;
 for(const button of document.querySelectorAll('[data-mode-choice]'))button.setAttribute('aria-pressed',String(button.dataset.modeChoice===mode));
 $('#text').placeholder=mode==='ask'?'问问过去的自己…':'把这一刻，轻轻记下来…';
 $('#modeHint').textContent=mode==='ask'?'从你的记录中，找一个答案':'让零散的日常，有迹可循';
}
for(const button of document.querySelectorAll('[data-mode-choice]'))button.onclick=()=>chooseMode(button.dataset.modeChoice);
for(const button of document.querySelectorAll('[data-prompt]'))button.onclick=()=>{chooseMode(button.dataset.mode);$('#text').value=button.dataset.prompt;$('#text').focus()};
$('#older').onclick=async()=>{const button=$('#older');button.disabled=true;try{await load(true)}catch(error){$('#notice').textContent=error.message}finally{button.disabled=false}};
$('#commandsBtn').onclick=()=>$('#commands').showModal();$('#accountBtn').onclick=()=>$('#account').showModal();
for(const button of document.querySelectorAll('[data-close]'))button.onclick=()=>$('#'+button.dataset.close).close();
$('#logout').onclick=async()=>{try{await api('console/auth/logout',{});channel?.postMessage('changed');location.replace('/chat')}catch(error){$('#passwordError').textContent=error.message}};
$('#passwordForm').onsubmit=async event=>{event.preventDefault();const button=$('#passwordForm button');button.disabled=true;try{await api('console/auth/password',{current_password:$('#currentPassword').value,new_password:$('#newPassword').value});channel?.postMessage('changed');location.replace('/chat')}catch(error){$('#passwordError').textContent=error.message}finally{button.disabled=false}};
setInterval(async()=>{
 if(!account||document.hidden||polling)return;polling=true;
 try{const current=await api('console/auth/me');if(current.user_id!==account.user_id||current.is_admin!==account.is_admin){location.reload();return}const pending=rows.filter(row=>row.status==='processing');if(pending.length){const stick=$('#chat').scrollHeight-$('#chat').scrollTop-$('#chat').clientHeight<100;const updated=await Promise.all(pending.map(row=>api('chat/messages/'+encodeURIComponent(row.id))));rows=rows.map(row=>updated.find(item=>item.id===row.id)||row);render();if(stick)$('#chat').scrollTo(0,$('#chat').scrollHeight)}}catch(error){$('#notice').textContent=error.message}finally{polling=false}
},2500);
(async()=>{try{const options=await api('console/auth/options');if(options.mode!=='accounts'){location.replace('/console');return}const response=await fetch('/api/console/auth/me',{cache:'no-store'});if(response.status===401){$('#login').hidden=false;return}if(!response.ok)throw Error('登录服务暂不可用，请稍后刷新');await connect(await response.json())}catch(error){$('#login').hidden=false;$('#loginError').textContent=error.message}})();
