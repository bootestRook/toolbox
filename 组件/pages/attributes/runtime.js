'use strict';
const setField=api('field_set_value','void',['pointer','pointer','pointer']);
// This build uses pointer-sized GC handles (verified by allocation and release).
const pin=api('gchandle_new','pointer',['pointer','bool']),unpin=api('gchandle_free','void',['pointer']);
const valueSize=api('class_value_size','int',['pointer','pointer']);
if(valueSize(LC,Memory.alloc(4))!==40)throw Error('耗蓝配置结构不匹配，已停止。');
const ctorInfo=method(LC,'.ctor',2),ctor=new NativeFunction(ctorInfo.readPointer(),'void',['pointer','float','float','pointer']);
const manaField=field(AC,'ManaCost'),records=new Map();
let prepared=null,sequence=0,pending=null,closing=false,notice='',guardError='',nextGuard=0;
function hex(b){return Array.from(new Uint8Array(b)).map(v=>v.toString(16).padStart(2,'0')).join('');}
function raw(a){return read(a,'ManaCost','buffer').readByteArray(40);}
function copy(b){const p=Memory.alloc(40);p.writeByteArray(b);return p;}
function restoreRecord(key){
 const r=records.get(key);if(!r)return;
 const current=hex(raw(r.a));
 if(current!==r.appliedHex&&current!==r.originalHex)throw Error('该技能配置已被其他操作改变，无法覆盖恢复；请重启游戏恢复。');
 setField(r.a,manaField,r.original);
 if(hex(raw(r.a))!==r.originalHex)throw Error('恢复回读不一致，请保留工具并重试。');
 records.delete(key);unpin(r.handle);
}
function guard(c){
 if(Attributes.guard(c))notice='角色已变化，人物属性已恢复。';
 for(const [key,r] of records){
  let equipped=false;
  if(c.ready&&c.identity===r.identity)for(let i=0;i<4;i++)if(slotObject(c,i).equals(r.a))equipped=true;
  if(!equipped){restoreRecord(key);notice='角色或装备技能已变化，相关修改已恢复。';}
 }
}
function snapshot(){
 const c=context();guard(c);
 const rows=c.ready?[0,1,2,3].map(slot=>{
  const result=row(c,slot);if(result.empty)return result;
  const record=records.get(slotObject(c,slot).toString());
  return {...result,modified:!!record,target:record?record.target:null,originalFinal:record?record.originalFinal:null};
 }):[];
 return {ready:c.ready,identity:c.identity,mode:c.mode,profile:c.profile,rows,attributes:Attributes.rows(c),
  modified:records.size+Attributes.count(),notice,guardError};
}
function preview(slot,id,identity,target){
 const state=snapshot(),c=context();if(!state.ready||c.identity!==identity)throw Error('当前角色已变化，请重新读取后应用。');
 const a=slotObject(c,slot);if(a.isNull()||objectId(a)!==id)throw Error('该槽位技能已变化，请重新读取。');
 const input=solveFinalCost(target,value=>evaluatedCost(c,a,value));
 const value=Memory.alloc(40);ctor(value,input,0,ctorInfo);
 if(evaluatedCost(c,a,wk(value,A.unbox(call(c.ctrl,'bcu',[a])).readS32(),wkInfo))!==target)
  throw Error('目标值计算校验未通过，未修改。');
 const current=raw(a),old=records.get(a.toString());
 if(old&&hex(current)!==old.appliedHex)throw Error('技能配置已经改变，请先恢复或重启游戏。');
 const token=String(++sequence);
 prepared={token,expires:Date.now()+15000,a,slot,id,identity,target,value,currentHex:hex(current),before:row(c,slot)};
 return {token,skill:prepared.before,target,calculatedBase:input,identity,pid:Process.id,currentHex:prepared.currentHex,originalHex:old?old.originalHex:prepared.currentHex};
}
function apply(token){
 const plan=prepared;prepared=null;
 if(!plan||plan.token!==token||Date.now()>plan.expires)throw Error('操作准备已过期，请重新应用。');
 const c=context();guard(c);const a=slotObject(c,plan.slot);
 if(c.identity!==plan.identity||!a.equals(plan.a)||objectId(a)!==plan.id)throw Error('角色或技能已变化，未修改。');
 if(hex(raw(a))!==plan.currentHex)throw Error('原始配置已变化，未修改。');
 const key=a.toString(),existing=records.get(key),previous=copy(raw(a));
 const previousApplied=existing?existing.appliedHex:null,previousTarget=existing?existing.target:null;
 const r=existing||{a,id:plan.id,identity:plan.identity,original:copy(raw(a)),originalHex:plan.currentHex,originalFinal:plan.before.final,handle:pin(a,0)};
 r.appliedHex=hex(plan.value.readByteArray(40));r.target=plan.target;records.set(key,r);
 try{
  setField(a,manaField,plan.value);
  if(hex(raw(a))!==r.appliedHex||finalCost(c,a)!==plan.target)throw Error('写入后的最终耗蓝不符合目标，已撤回此次修改。');
  notice=plan.before.name+'：最终耗蓝已改为 '+plan.target+'，回读一致。';guardError='';
  return {ok:true,before:plan.before,after:row(c,plan.slot),state:snapshot()};
 }catch(error){
  setField(a,manaField,previous);
  if(hex(raw(a))!==plan.currentHex)throw Error('修改未完成且恢复回读不一致，请保留工具并重试恢复。');
  if(existing){r.appliedHex=previousApplied;r.target=previousTarget;}else{records.delete(key);unpin(r.handle);}
  throw error;
 }
}
function restore(slot,id,identity){
 prepared=null;
 if(slot===null){for(const key of Array.from(records.keys()))restoreRecord(key);Attributes.restore(null,null,context());}
 else{
  const c=context();if(c.identity!==identity)throw Error('角色已变化，请点击全部恢复。');
  const a=slotObject(c,slot);if(a.isNull()||objectId(a)!==id)throw Error('技能已变化，请点击全部恢复。');
  restoreRecord(a.toString());
 }
 guardError='';notice=slot===null?'已恢复全部人物属性和技能耗蓝，并回读核对。':'已恢复原始耗蓝配置并回读核对。';return snapshot();
}
const listener=Interceptor.attach(method(GC,'Update').readPointer(),{onLeave(){
 if(closing)return;
 if((records.size||Attributes.count())&&Date.now()>=nextGuard){nextGuard=Date.now()+500;
  try{guard(context());guardError='';}catch(e){guardError=e.message;}
 }
 if(!pending)return;const work=pending;pending=null;clearTimeout(work.timer);
 try{work.resolve(work.fn());}catch(e){work.reject(e);}
}});
function main(fn){return new Promise((resolve,reject)=>{
 if(closing){reject(Error('工具正在关闭。'));return;}
 if(pending){reject(Error('上一项操作尚未完成。'));return;}
 const task={fn,resolve,reject,timer:null};task.timer=setTimeout(()=>{if(pending===task){pending=null;reject(Error('游戏主线程未响应，请返回游戏后重试。'));}},7000);pending=task;
});}
rpc.exports={
 snapshot(){return main(snapshot);},preview(slot,id,identity,target){return main(()=>preview(slot,id,identity,target));},
 apply(token){return main(()=>apply(token));},restore(slot,id,identity){return main(()=>restore(slot,id,identity));},
 previewattribute(key,identity,target){return main(()=>Attributes.preview(key,identity,target,context()));},
 applyattribute(token){return main(()=>{
  const result=Attributes.apply(token,context());
  notice=result.after.name+'：基础值已更新，最终值已重新读取。';guardError='';
  return {...result,state:snapshot()};
 });},
 restoreattribute(key,identity){return main(()=>{
  Attributes.restore(key,identity,context());guardError='';notice='已恢复该项人物属性并回读核对。';return snapshot();
 });},
 close(){return main(()=>{restore(null,null,null);closing=true;return {ok:true,restored:true};}).then(r=>{listener.detach();return r;});}
};
