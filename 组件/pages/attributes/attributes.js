'use strict';
// Native base-field edits. Final values always come from Player.biz(StatType).
// No save synchronization, detector, report or combat hooks are installed here.
const Attributes=(()=>{
 const CC=cls('Character'),PC=cls('Player'),ST=cls('StatType');
 const OF=cls('ObscuredFloat','CodeStage.AntiCheat.ObscuredTypes','ACTk.Runtime.dll');
 const set=api('field_set_value','void',['pointer','pointer','pointer']);
 const pin=api('gchandle_new','pointer',['pointer','bool']),unpin=api('gchandle_free','void',['pointer']);
 const valueSize=api('class_value_size','int',['pointer','pointer']);
 if(valueSize(OF,Memory.alloc(4))!==20)throw Error('人物属性结构不匹配，已停止连接。');
 const ctorInfo=method(OF,'.ctor',1),ctor=new NativeFunction(ctorInfo.readPointer(),'void',['pointer','float','pointer']);
 const methods=api('class_get_methods','pointer',['pointer','pointer']);
 const methodName=api('method_get_name','pointer',['pointer']);
 const ret=api('method_get_return_type','pointer',['pointer']),typeName=api('type_get_name','pointer',['pointer']);
 let decode=null;const it=Memory.alloc(8);it.writePointer(NIL);let m;
 while(!(m=methods(OF,it)).isNull()){
  if(methodName(m).readUtf8String()==='op_Implicit'&&typeName(ret(m)).readUtf8String()==='System.Single')decode=m;
 }
 if(!decode)throw Error('人物属性读取接口不匹配。');
 const defs=[
  {key:'crit_chance',name:'暴击率',field:'BaseCritChance',stat:'CritChance',scale:100,unit:'%',min:0,max:100},
  {key:'crit_damage',name:'暴击伤害',field:'BaseCritDamage',stat:'CritDamage',scale:100,unit:'%',min:0,max:5000},
  {key:'attack_speed',name:'攻速加成',field:'BaseAttackSpeed',stat:'AttackSpeed',scale:100,unit:'%',min:0,max:2000},
  {key:'move_speed',name:'移动速度',field:'BaseMoveSpeed',stat:'MoveSpeed',scale:1,unit:'',min:0,max:100},
  {key:'dodge',name:'闪避率',field:'BaseDodgeChance',stat:'Dodge',scale:100,unit:'%',min:0,max:100},
 ];
 for(const d of defs){d.f=field(CC,d.field);d.enum=i32(read(NIL,d.stat,'int',ST));}
 const records=new Map();let prepared=null,sequence=0;
 const hex=b=>Array.from(new Uint8Array(b)).map(v=>v.toString(16).padStart(2,'0')).join('');
 const raw=(p,d)=>read(p,d.field,'buffer',CC).readByteArray(20);
 const copy=b=>{const p=Memory.alloc(20);p.writeByteArray(b);return p;};
 function base(p,d){
  const data=read(p,d.field,'buffer',CC),argv=Memory.alloc(8),ex=Memory.alloc(8);
  argv.writePointer(data);ex.writePointer(NIL);
  const r=A.invoke(decode,NIL,argv,ex);
  if(!ex.readPointer().isNull())throw Error('人物属性读取失败。');
  return A.unbox(r).readFloat()*d.scale;
 }
 function row(c,d){
  const b=base(c.p,d),final=A.unbox(call(c.p,'biz',[d.enum],PC)).readDouble()*d.scale;
  if(!Number.isFinite(b)||!Number.isFinite(final))throw Error('人物属性读取到无效数值。');
  const r=records.get(d.key);
  return {key:d.key,name:d.name,base:b,final,unit:d.unit,min:d.min,max:d.max,
   modified:!!r,target:r?r.target:null,originalBase:r?r.originalBase:null};
 }
 function restoreOne(key){
  const r=records.get(key);if(!r)return;
  const current=hex(raw(r.p,r.d));
  if(current!==r.appliedHex&&current!==r.originalHex)throw Error(r.d.name+'已被其他操作改变，无法覆盖恢复；请重启游戏恢复。');
  set(r.p,r.d.f,r.original);
  if(hex(raw(r.p,r.d))!==r.originalHex)throw Error(r.d.name+'恢复回读不一致，请保留工具重试。');
  records.delete(key);unpin(r.handle);
 }
 function guard(c){
  let changed=false;
  for(const [key,r] of records)if(!c.ready||c.identity!==r.identity){restoreOne(key);changed=true;}
  return changed;
 }
 function preview(key,identity,target,c){
  guard(c);const d=defs.find(d=>d.key===key);
  if(!c.ready||c.identity!==identity)throw Error('当前角色已变化，请重新读取后应用。');
  if(!d||typeof target!=='number'||!Number.isFinite(target)||target<d.min||target>d.max)throw Error('目标基础值超出输入范围。');
  const current=raw(c.p,d),old=records.get(key);
  if(old&&hex(current)!==old.appliedHex)throw Error('属性已被其他操作改变，请先恢复或重启游戏。');
  const value=Memory.alloc(20);ctor(value,target/d.scale,ctorInfo);
  const token='attribute-'+(++sequence),before=row(c,d);
  prepared={token,expires:Date.now()+15000,c,d,target,value,currentHex:hex(current),before};
  return {token,kind:'attribute',attribute:before,target,identity,pid:Process.id,
   currentHex:prepared.currentHex,originalHex:old?old.originalHex:prepared.currentHex};
 }
 function apply(token,c){
  const p=prepared;prepared=null;guard(c);
  if(!p||p.token!==token||Date.now()>p.expires)throw Error('操作准备已过期，请重新应用。');
  if(!c.ready||c.identity!==p.c.identity)throw Error('角色已变化，未修改属性。');
  const {d,target}=p,current=raw(c.p,d);
  if(hex(current)!==p.currentHex)throw Error('原始属性已变化，未修改。');
  const old=records.get(d.key),previous=copy(current);
  const previousHex=old?old.appliedHex:null,previousTarget=old?old.target:null;
  const r=old||{p:c.p,d,identity:c.identity,original:copy(current),originalHex:p.currentHex,
   originalBase:p.before.base,handle:pin(c.p,0)};
  r.target=target;r.appliedHex=hex(p.value.readByteArray(20));records.set(d.key,r);
  try{
   set(c.p,d.f,p.value);
   const after=row(c,d);
   if(hex(raw(c.p,d))!==r.appliedHex||Math.abs(after.base-target)>Math.max(0.0001,Math.abs(target)*1e-6))
    throw Error('属性写入回读不一致，已撤回此次修改。');
   return {ok:true,before:p.before,after};
  }catch(error){
   set(c.p,d.f,previous);
   if(hex(raw(c.p,d))!==p.currentHex)throw Error('属性修改未完成且恢复失败，请保留工具重试恢复。');
   if(old){r.appliedHex=previousHex;r.target=previousTarget;}else{records.delete(d.key);unpin(r.handle);}
   throw error;
  }
 }
 function restore(key,identity,c){
  prepared=null;
  if(key===null){for(const key of Array.from(records.keys()))restoreOne(key);}
  else{
   if(c.identity!==identity)throw Error('角色已变化，请点击全部恢复。');
   if(!defs.some(d=>d.key===key))throw Error('未知人物属性。');
   restoreOne(key);
  }
 }
 return {preview,apply,restore,guard,rows:c=>c.ready?defs.map(d=>row(c,d)):[],count:()=>records.size};
})();
