// Commands are executed only from HotUpdateCaller.Update on the game thread.
const activeLocks = new Map();
const changedToggles = new Map();
const toggleNames = {lock_durability:'LockFurnitureDurability',lock_exposure:'LockExploreExposure'};
let lastHeartbeat=Date.now(), lastLockUpdate=0, lockActor='', lockError='';

function actorContext(){
 const manager=singleton('GameSaveManager');
 if(manager.isNull()||!data(manager,'IsInBattle'))throw Error('请先进入游戏存档');
 const world=singleton('BattleLogicWorld'),role=call(data(world,'_AgentManager'),'GetLeadingRole');
 if(role.isNull())throw Error('角色尚未就绪，请等待场景加载');
 return {world,role,components:readComponents(role),id:role.toString()};
}
function valueRow(snapshot,key){return snapshot.attributes.concat(snapshot.resources).find(x=>x.key===key);}
function checkedValue(row,value){
 if(!row||!Number.isFinite(value))throw Error('无效的数值项目');
 if(row.min!==null&&row.min!==undefined&&value<row.min)throw Error(row.label+'不能小于 '+row.min);
 if(row.max!==null&&row.max!==undefined&&value>row.max)throw Error(row.label+'不能大于 '+row.max);
 if((row.key==='money'||row.key==='faith'||row.is_single===false)&&!Number.isInteger(value))throw Error(row.label+'必须是整数');
 return value;
}
function applyValue(key,value,ctx){
 if(key==='money'){if(data(ctx.components.UserComponent,'Money')!==value)call(ctx.components.UserComponent,'SetMoney',[value]);return;}
 if(key==='faith'){
  const f=data(ctx.world,'_FaithManager'),old=readBoxedInt(f,'GetFaithPoint');
  if(value!==old)call(f,'AddFaithPoint',[value-old,{string:'GM'}]);return;
 }
 if(key==='stored_power'){
  const p=data(ctx.world,'_PowerManager'),delta=value-data(p,'CurrentStoredPower');
  if(delta>0)call(p,'InjectPower',[{float:delta}]);else if(delta<0)call(p,'ConsumeStoredPower',[{float:-delta}]);return;
 }
 const attr=readEnum('AttrName')[key],a=ctx.components.AttributeComponent;
 if(attr===undefined||!a)throw Error('不支持的属性');
 const isFloat=readEnumArgument(a,'IsSingle',attr,'bool');
 const current=readEnumArgument(a,isFloat?'GetTotalValue_Float':'GetTotalValue_Int',attr,isFloat?'float':'int');
 if(Math.abs(current-value)<0.002)return;
 const strengthening=readEnumArgument(a,isFloat?'GetStrengtheningValue_Float':'GetStrengtheningValue_Int',attr,isFloat?'float':'int');
 const baseValue=value-strengthening;
 call(a,isFloat?'SetInitValue_Float':'SetInitValue_Int',[attr,isFloat?{float:baseValue}:baseValue]);
}
function getToggle(key){return !!A.unbox(invoke(cls('WebGm'),NULL,'get_'+toggleNames[key])).readU8();}
function setToggle(key,value){invoke(cls('WebGm'),NULL,'set_'+toggleNames[key],[!!value]);}
function releaseAll(){
 activeLocks.clear();
 for(const [key,value] of changedToggles)setToggle(key,value);
 changedToggles.clear();lockActor='';lockError='';
}
function lockTick(){
 const now=Date.now();if(now-lastLockUpdate<200)return;lastLockUpdate=now;
 if(!activeLocks.size&&!changedToggles.size)return;
 if(now-lastHeartbeat>4500){releaseAll();return;}
 try{
  const ctx=actorContext();
  if(lockActor&&ctx.id!==lockActor){releaseAll();lockError='角色已切换，已解除原角色锁定';return;}
  const state=readSnapshot(false);
  for(const [key,value] of activeLocks){
   try{checkedValue(valueRow(state,key),value);applyValue(key,value,ctx);}
   catch(e){activeLocks.delete(key);lockError='已解除失效锁定：'+String(e);}
  }
  const after=readSnapshot(false);
  for(const [key,value] of activeLocks){const row=valueRow(after,key);if(!row||Math.abs(row.value-value)>0.02){activeLocks.delete(key);lockError='游戏规则未接受锁定目标，已解除该项锁定';}}
 }catch(e){releaseAll();lockError='已解除锁定：'+String(e);}
}
function fullSnapshot(){
 lastHeartbeat=Date.now();const s=readSnapshot();
 s.locks=Object.fromEntries(activeLocks);
 s.toggles=Object.fromEntries(Object.keys(toggleNames).map(k=>[k,getToggle(k)]));
 s.message=lockError||(s.in_game?'已连接当前存档':'已连接，请进入游戏存档');
 return s;
}
function executeCommand(action,payload){
 lastHeartbeat=Date.now();
 if(action==='release_locks'){releaseAll();return {ok:true,verified:true,message:'已解除本工具启用的全部锁定'};}
 const ctx=actorContext(),before=readSnapshot(false);
 if(lockActor&&ctx.id!==lockActor)releaseAll();
 if(action==='set_value'||action==='lock'){
  const key=payload.key,row=valueRow(before,key),enabled=!!payload.enabled;
  if(action==='lock'&&!enabled){activeLocks.delete(key);return {ok:true,verified:true,message:'已解除锁定'};}
  const value=checkedValue(row,payload.value);applyValue(key,value,ctx);
  const after=valueRow(readSnapshot(false),key),verified=Math.abs(after.value-value)<0.02;
  if(verified&&(action==='lock'||activeLocks.has(key))){activeLocks.set(key,value);lockActor=ctx.id;}
  if(!verified)activeLocks.delete(key);
  const display=Number(after.value.toFixed(3));
  return {ok:verified,verified,value:after.value,message:verified?row.label+'已'+(action==='lock'?'设定并锁定':'修改')+'为 '+display:row.label+'当前为 '+display+'，游戏规则未接受目标值'};
 }
 if(action==='add_item'){
  const id=payload.id,count=payload.count,entry=readCatalog().find(i=>i.id===id);
  if(!entry||!Number.isInteger(count)||count<1||count>9999)throw Error('物品或数量不合法');
  const im=data(ctx.world,'_ItemManager');
  const redirected=readBoxedInt(im,'RedirectRetiredItemId',[id]);
  if(redirected!==id)throw Error('该物品已经退役，请选择当前物品编号 '+redirected);
  const prior=readBoxedInt(im,'GetLeadingRoleItemCount',[id]);
  gmMessage({msgHead:20,ItemConfigId:id,Count:count,RequestId:payload.request_id});
  const current=readBoxedInt(im,'GetLeadingRoleItemCount',[id]),added=current-prior;
  return {ok:added===count,verified:true,added,requested:count,current,message:added===count?'已添加 '+entry.name+' × '+added:'背包容量或游戏规则限制：实际添加 '+added+' / '+count+'，未自动重试'};
 }
 if(action==='toggle'){
  const key=payload.key;if(!(key in toggleNames))throw Error('不支持的锁定功能');
  const old=getToggle(key);if(!changedToggles.has(key))changedToggles.set(key,old);
  setToggle(key,!!payload.enabled);lockActor=ctx.id;
  return {ok:getToggle(key)===!!payload.enabled,verified:true,message:payload.enabled?'已开启锁定':'已关闭锁定'};
 }
 if(action==='skill'){
  const type=readEnum('ProficiencyType')[payload.key];
  if(type===undefined||!Number.isInteger(payload.amount)||payload.amount<=0||payload.amount>100000)throw Error('熟练经验参数不合法');
  const p=data(ctx.world,'_ProficiencyManager'),oldLevel=readBoxedInt(p,'GetLevel',[type]),oldExp=readBoxedInt(p,'GetExp',[type]);
  call(p,'AddExp',[type,null,payload.amount,0,0,1]);
  const level=readBoxedInt(p,'GetLevel',[type]),exp=readBoxedInt(p,'GetExp',[type]);
  const changed=level!==oldLevel||exp!==oldExp;
  return {ok:changed,verified:true,level,exp,message:changed?'熟练经验已变更：等级 '+level+'，经验 '+exp:'该项未发生变化，可能已达游戏上限'};
 }
 if(action==='restore_status'){
  for(const row of before.attributes.filter(r=>['Satiety','Morale','Stamina','Health','Vitality'].includes(r.key))){applyValue(row.key,row.max,ctx);}
  const values=readSnapshot(false).attributes.filter(r=>['Satiety','Morale','Stamina','Health','Vitality'].includes(r.key));
  for(const row of values){if(activeLocks.has(row.key)){if(Math.abs(row.value-row.max)<0.02)activeLocks.set(row.key,row.max);else activeLocks.delete(row.key);}}
  const ok=values.every(r=>Math.abs(r.value-r.max)<0.02);
  return {ok,verified:true,message:ok?'五项人物状态已恢复至当前上限':'已执行恢复，部分数值受游戏规则限制'};
 }
 if(action==='save'){
  call(singleton('GameSaveManager'),'SaveGame');
  return {ok:true,verified:false,message:'已调用游戏保存接口；存档写入结果以文件校验为准'};
 }
 throw Error('不支持的命令');
}
rpc.exports.catalog=()=>main(()=>readCatalog());
rpc.exports.snapshot=()=>main(()=>fullSnapshot());
rpc.exports.execute=(action,payload)=>main(()=>executeCommand(action,payload));
rpc.exports.dispose=()=>main(()=>{releaseAll();if(gmHandle){handleFree(gmHandle);gmHandle=0;gm=NULL;}return true;});
// Emergency cleanup touches only our maps, plain static bool setters and the GC handle.
// It never calls Unity scene APIs and is safe on an attached IL2CPP worker thread.
rpc.exports.emergencydispose=()=>{
 const thread=A.attach(A.domain());
 try{releaseAll();if(gmHandle){handleFree(gmHandle);gmHandle=0;gm=NULL;}return true;}
 finally{api('thread_detach','void',['pointer'])(thread);}
};
