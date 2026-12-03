'use strict';
// Experience-potion edits share the existing runtime's serialized main-thread queue.
function createXpPotion(R) {
 const {api,cls,method,field,value,call,array,list,singleton,player,game,currentIdentity,i32,A,NIL}=R;
 const sizeOf=api('class_value_size','int',['pointer','pointer']);
 const offsetOf=api('field_get_offset','int',['pointer']);
 const stringNew=api('string_new','pointer',['pointer']);
 const LF=cls('LeveledFloat'),LM=cls('LeveledStatModifier');
 if(sizeOf(LF,Memory.alloc(4))!==40||sizeOf(LM,Memory.alloc(4))!==56||offsetOf(field(LM,'Value'))!==24)
  throw Error('经验药水数值结构不匹配，已停止连接。');
 const ci=method(LF,'.ctor',2),construct=new NativeFunction(ci.readPointer(),'void',['pointer','float','float','pointer']);
 const ri=method(LF,'wm',1),evaluate=new NativeFunction(ri.readPointer(),'float',['pointer','int','pointer']);
 let key=NIL,keyHandle=null;
 let record=null,prepared=null,sequence=0,notice='';
 function hex(p){return Array.from(new Uint8Array(p.readByteArray(40))).map(v=>v.toString(16).padStart(2,'0')).join('');}
 function copy(p){const b=Memory.alloc(40);b.writeByteArray(p.readByteArray(40));return b;}
 function scalar(p){return evaluate(copy(p),1,ri);}
 function lookup(dict,k,size=8){const out=Memory.alloc(size);const found=call(dict,'TryGetValue',[k,out]);return !found.isNull()&&A.unbox(found).readU8()?out:null;}
 function context(){
  if(key.isNull()){key=stringNew(Memory.allocUtf8String('ExpPotion1'));keyHandle=A.pin(key,0);}
  const g=game(),save=singleton('SaveSystem','<ncs>k__BackingField');
  const identity=save.isNull()?'':currentIdentity();
  if(g.isNull()||save.isNull()||value(g,'muk','int')!==1)return {ready:false,identity,reason:'进入角色后读取经验药水。'};
  const p=player();if(p.isNull())return {ready:false,identity,reason:'等待角色就绪。'};
  const controller=value(p,'<lql>k__BackingField');
  const dict=value(save,'ndu');if(dict.isNull()||controller.isNull())return {ready:false,identity,reason:'等待药水配置加载。'};
  const found=lookup(dict,key);if(!found)return {ready:false,identity,reason:'当前目录没有经验药水。'};
  const data=found.readPointer();
  const behaviors=list(value(data,'Behaviors'));
  if(behaviors.length!==1)throw Error('经验药水效果结构已变化。');
  const b=behaviors[0];if(!A.objectClass(b).equals(cls('StatModifierBehavior')))throw Error('经验药水效果类型不匹配。');
  const modifiers=value(b,'Modifiers');
  if(Number(A.arrayLength(modifiers))!==1)throw Error('经验药水修正数量已变化。');
  const element=modifiers.add(32);
  if(element.readS32()!==41||element.add(4).readS32()!==0)throw Error('经验药水目标属性不匹配。');
  const active=list(value(controller,'los')).find(e=>value(e,'lnw').equals(data))||NIL;
  return {ready:true,identity,p,controller,data,modifiers,at:element.add(8),active};
 }
 function total(c){return A.unbox(call(c.p,'biz',[i32(41)])).readDouble();}
 function flat(c){const found=lookup(value(c.controller,'lov'),i32(41));return found?found.readDouble():0;}
 function state(c=context()){
  if(!c.ready)return {ready:false,active:false,modified:!!record,notice,reason:c.reason};
  return {ready:true,identity:c.identity,active:!c.active.isNull(),base:scalar(c.at),durationSeconds:scalar(c.data.add(offsetOf(field(cls('StatusEffectData'),'Duration')))),
   totalBonus:total(c),statusFlatBonus:flat(c),modified:!!record,originalBase:record?scalar(record.original):scalar(c.at),target:record?record.target:null,notice};
 }
 function refresh(controller){if(!controller.isNull()&&!controller.add(16).readPointer().isNull())call(controller,'bgb');}
 function verifyApplied(c,plan){
  if(hex(c.at)!==hex(plan.bytes))throw Error('药水配置回读不一致。');
  const after=state(c),delta=after.statusFlatBonus-plan.before.statusFlatBonus;
  if(!Number.isFinite(after.totalBonus)||Math.abs(delta-plan.delta)>1e-5*Math.max(1,Math.abs(plan.delta)))
   throw Error('药水属性刷新未通过核对。');
  return after;
 }
 function restore(){
  prepared=null;
  if(!record)return state();
  const r=record,current=hex(r.at);
  if(current!==r.appliedHex&&current!==r.originalHex)throw Error('药水配置被其他操作改变，无法覆盖恢复；请重启游戏。');
  r.at.writeByteArray(r.original.readByteArray(40));
  if(hex(r.at)!==r.originalHex)throw Error('药水原始配置恢复未通过核对，请保留工具。');
  refresh(r.controller);
  const c=context();if(c.ready&&!c.controller.equals(r.controller))refresh(c.controller);
  record=null;r.handles.forEach(h=>A.unpin(h));notice='经验药水已恢复原始加成。';return state(c);
 }
 function guard(){
  if(!record)return;
  const c=context();
  if(!c.ready||c.identity!==record.identity||!c.p.equals(record.p)||c.active.isNull()||!c.active.equals(record.active)){
   restore();notice='角色或药水状态已变化，药水加成已恢复。';
  }
 }
 function preview(input,identity){
  guard();const c=context();
  if(!c.ready||identity!==c.identity)throw Error('当前角色已变化，请重新读取后应用。');
  if(c.active.isNull())throw Error('经验药水尚未生效，请先在游戏中使用药水。');
  if(typeof input!=='number'||!Number.isFinite(input)||input<0||input>100)throw Error('请输入 0 至 100 的加成系数，例如 1 表示增加 100%。');
  if(record&&hex(c.at)!==record.appliedHex)throw Error('药水配置已被其他操作改变，请先恢复。');
  const target=Math.fround(input),bytes=Memory.alloc(40);construct(bytes,target,0,ci);
  const before=state(c),oldAtLevel=evaluate(copy(c.at),value(c.active,'lob','int'),ri);
  const coefficient=value(c.active,'loc','float');
  const stacks=value(c.data,'Stackable','bool')?Math.max(1,value(c.active,'loa','int')):1;
  const delta=(target-oldAtLevel)*coefficient*stacks;
  const token=String(++sequence);
  prepared={token,expires:Date.now()+15000,c,bytes,target,delta,before,currentHex:hex(c.at)};
  return {token,pid:Process.id,identity,target,before,currentHex:prepared.currentHex,originalHex:record?record.originalHex:prepared.currentHex};
 }
 function apply(token){
  const plan=prepared;prepared=null;
  if(!plan||plan.token!==token||Date.now()>plan.expires)throw Error('操作准备已过期，请重新应用。');
  guard();const c=context();
  if(!c.ready||c.identity!==plan.c.identity||!c.p.equals(plan.c.p)||!c.active.equals(plan.c.active)||c.active.isNull()||!c.at.equals(plan.c.at))throw Error('角色或药水已变化，未修改。');
  if(hex(c.at)!==plan.currentHex)throw Error('药水配置已变化，未修改。');
  const previous=copy(c.at),existing=record,previousHex=existing?existing.appliedHex:null,previousTarget=existing?existing.target:null;
  const r=existing||{...c,original:copy(c.at),originalHex:plan.currentHex,handles:[c.modifiers,c.data,c.controller,c.p,c.active].map(p=>A.pin(p,0))};
  r.appliedHex=hex(plan.bytes);r.target=plan.target;record=r;
  try{
   c.at.writeByteArray(plan.bytes.readByteArray(40));refresh(c.controller);
   const after=verifyApplied(c,plan);notice='药水加成已应用，配置和属性缓存回读一致。';
   return {ok:true,before:plan.before,after};
  }catch(error){
   c.at.writeByteArray(previous.readByteArray(40));
   if(existing){r.appliedHex=previousHex;r.target=previousTarget;}
   refresh(c.controller);
   if(hex(c.at)!==plan.currentHex)throw Error('药水修改与恢复未完成，请保持工具开启。');
   if(existing){r.appliedHex=previousHex;r.target=previousTarget;}else{record=null;r.handles.forEach(h=>A.unpin(h));}
   throw error;
  }
 }
 return {snapshot(){guard();return state();},preview,apply,restore,guard,hasChanges:()=>!!record,close(){restore();if(keyHandle){A.unpin(keyHandle);keyHandle=null;key=NIL;}}};
}
