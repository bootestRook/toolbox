'use strict';
const NIL = ptr(0);
const module = Process.getModuleByName('GameAssembly.dll');
function api(name, result, args) { return new NativeFunction(module.getExportByName('il2cpp_' + name), result, args); }
const A = {
 domain: api('domain_get', 'pointer', []), assemblies: api('domain_get_assemblies', 'pointer', ['pointer','pointer']),
 image: api('assembly_get_image','pointer',['pointer']), imageName: api('image_get_name','pointer',['pointer']),
 classFromName: api('class_from_name','pointer',['pointer','pointer','pointer']), objectClass: api('object_get_class','pointer',['pointer']),
 method: api('class_get_method_from_name','pointer',['pointer','pointer','int']),
 field: api('class_get_field_from_name','pointer',['pointer','pointer']), getField: api('field_get_value','void',['pointer','pointer','pointer']),
 getStatic: api('field_static_get_value','void',['pointer','pointer']),
 setRef: api('field_set_value_object','void',['pointer','pointer','pointer']),
 arrayRef: api('gc_wbarrier_set_field','void',['pointer','pointer','pointer']),
 classType: api('class_get_type','pointer',['pointer']), typeObject:api('type_get_object','pointer',['pointer']),
 pin:api('gchandle_new','pointer',['pointer','bool']), unpin:api('gchandle_free','void',['pointer']),
 invoke: api('runtime_invoke','pointer',['pointer','pointer','pointer','pointer']), unbox: api('object_unbox','pointer',['pointer']),
 arrayLength: api('array_length','uint64',['pointer']), arrayNew: api('array_new','pointer',['pointer','uint64']),
 chars: api('string_chars','pointer',['pointer']), stringLength: api('string_length','int',['pointer']),
 fields:api('class_get_fields','pointer',['pointer','pointer']), fname:api('field_get_name','pointer',['pointer']),
 ftype:api('field_get_type','pointer',['pointer']), foffset:api('field_get_offset','int',['pointer']), fflags:api('field_get_flags','uint',['pointer']),
 typeName:api('type_get_name','pointer',['pointer']), methods:api('class_get_methods','pointer',['pointer','pointer']),
 mname:api('method_get_name','pointer',['pointer']), mcount:api('method_get_param_count','uint',['pointer']),
 mparam:api('method_get_param','pointer',['pointer','uint']), ret:api('method_get_return_type','pointer',['pointer']),
};
function utf(p) { return p.isNull() ? '' : p.readUtf8String(); }
function str(p) { return p.isNull() ? '' : A.chars(p).readUtf16String(A.stringLength(p)); }
const images = new Map(), classes = new Map(), methods = new Map(), fields = new Map();
const size = Memory.alloc(8), assemblies = A.assemblies(A.domain(), size);
for(let i=0; i<size.readU32(); i++) { const image=A.image(assemblies.add(i*8).readPointer()); images.set(utf(A.imageName(image)),image); }
function cls(name, ns='', assembly='Assembly-CSharp.dll') {
 const key=assembly+':'+ns+':'+name;
 if(!classes.has(key)) { const image=images.get(assembly); if(!image)throw Error('缺少程序集 '+assembly); const c=A.classFromName(image,Memory.allocUtf8String(ns),Memory.allocUtf8String(name)); if(c.isNull())throw Error('找不到类型 '+name); classes.set(key,c); }
 return classes.get(key);
}
function method(c,name,count=0) { const key=c+':'+name+':'+count; if(!methods.has(key)){const p=A.method(c,Memory.allocUtf8String(name),count);if(p.isNull())throw Error('找不到方法 '+name);methods.set(key,p);}return methods.get(key);}
function field(c,name) { const key=c+':'+name;if(!fields.has(key)){const p=A.field(c,Memory.allocUtf8String(name));if(p.isNull())throw Error('找不到字段 '+name);fields.set(key,p);}return fields.get(key);}
function value(obj,name,kind='pointer',c=null) { const buf=Memory.alloc(128); const f=field(c||A.objectClass(obj),name); if(obj.isNull())A.getStatic(f,buf);else A.getField(obj,f,buf); return kind==='int'?buf.readS32():kind==='float'?buf.readFloat():kind==='bool'?buf.readU8()!==0:buf.readPointer(); }
function call(obj,name,args=[],c=null) {
 const m=method(c||A.objectClass(obj),name,args.length), exception=Memory.alloc(8);exception.writePointer(NIL);
 const argv=args.length?Memory.alloc(args.length*8):NIL;args.forEach((v,i)=>argv.add(i*8).writePointer(v));
 const result=A.invoke(m,obj,argv,exception);if(!exception.readPointer().isNull())throw Error('游戏方法执行失败：'+name);return result;
}
function i32(n){const v=Memory.alloc(4);v.writeS32(n);return v;}
function array(p) {if(p.isNull())return [];const n=Number(A.arrayLength(p));if(n>10000)throw Error('异常数组长度');return Array.from({length:n},(_,i)=>p.add(32+i*8).readPointer());}
function list(p) {if(p.isNull())return [];return array(value(p,'_items')).slice(0,value(p,'_size','int'));}
function singleton(name,fieldName){return value(NIL,fieldName,'pointer',cls(name));}
function manager(){return singleton('SlaveManager','<ngk>k__BackingField');}
function game(){return singleton('GameManager','<mue>k__BackingField');}
function objectName(p){return str(call(p,'get_name',[],cls('Object','UnityEngine','UnityEngine.CoreModule.dll')));}
function dictionarySlaves(m){
 const dict=value(m,'ngm'); if(dict.isNull())return [];
 const values=call(dict,'get_Values'), count=A.unbox(call(values,'get_Count')).readS32();
 if(count<1||count>500)throw Error('仆从目录尚未就绪');
 const result=A.arrayNew(cls('SlaveData'),count);call(values,'CopyTo',[result,i32(0)]);return array(result);
}
function passive(p){return {title:str(value(p,'Title')),name:str(call(p,'cgq')),description:str(call(p,'cgr'))};}
function ability(p){return {id:objectName(p),name:str(call(p,'sp')),description:str(call(p,'ss',[i32(1)])),animation:str(value(p,'AnimationTrigger'))};}
function slave(p,unlocked){return {id:objectName(p),name:str(call(p,'cgp')),species:value(p,'Species','int'),rarity:value(p,'Rarity','int'),capacity:value(p,'Capacity','int'),unlocked:unlocked.some(x=>x.equals(p)),passives:array(value(p,'Passives')).filter(x=>!x.isNull()).map(passive),abilities:array(value(p,'Abilities')).filter(x=>!x.isNull()).map(ability)};}
let originals=null, modified=null, lastNotice='', modeIdentity=null;
const roots=[],casts=[],mergedRoots=new Set();
function keep(p){if(!p.isNull())roots.push(A.pin(p,0));return p;}
function prepare(m){
 if(originals)return;
 originals=new Map();const unlocked=list(value(m,'ngn'));
 for(const p of dictionarySlaves(m)){const info=slave(p,unlocked);originals.set(info.id,{obj:keep(p),passives:keep(value(p,'Passives')),abilities:keep(value(p,'Abilities')),info});}
}
function currentIdentity(){const save=singleton('SaveSystem','<ncs>k__BackingField');return save.isNull()?'':value(save,'<nct>k__BackingField','int')+':'+value(save,'<ncu>k__BackingField','int');}
function enumName(type,n){const c=cls(type),it=Memory.alloc(8),b=Memory.alloc(8);it.writePointer(NIL);let f;while(!(f=A.fields(c,it)).isNull()){if(!(A.fflags(f)&16))continue;A.getStatic(f,b);if(b.readS32()===n)return utf(A.fname(f));}return 'Unknown';}
function player(){const g=game();return g.isNull()?NIL:call(g,'dih');}
const xpPotion=createXpPotion({api,cls,method,field,value,call,array,list,singleton,player,game,currentIdentity,i32,A,NIL});
function stats(){const p=player();if(p.isNull())return {};const result={};for(const name of ['LifeOnHit','CritChance','AttackSpeed','PhysicalDamage','MaxHealth']){
 const f=A.field(cls('StatType'),Memory.allocUtf8String(name));if(f.isNull())continue;const b=Memory.alloc(4);A.getStatic(f,b);const v=call(p,'biz',[b]);result[name]=v.isNull()?null:A.unbox(v).readDouble();
 }return result;}
function controllers(){const type=A.typeObject(A.classType(cls('SlaveAbilityController')));return array(call(NIL,'FindObjectsByType',[type,i32(0),i32(0)],cls('Object','UnityEngine','UnityEngine.CoreModule.dll')));}
function appliedAbilities(){return controllers().flatMap(c=>array(value(c,'lno')).filter(p=>!p.isNull()).map(p=>objectName(p)));}
function snapshot(includeCatalog=false){
 const experiencePotion=xpPotion.snapshot();
 const m=manager(), g=game();if(m.isNull()||g.isNull())return {ready:false,reason:'等待进入角色',experiencePotion};
 prepare(m);const unlocked=list(value(m,'ngn')),active=value(m,'ngo');
 const save=singleton('SaveSystem','<ncs>k__BackingField');
 const mode=save.isNull()?null:value(save,'<nct>k__BackingField','int');
 const inGame=value(g,'muk','int')===1&&!player().isNull();
 return {ready:inGame&&!active.isNull(),current:active.isNull()?null:slave(active,unlocked),catalog:includeCatalog?Array.from(originals.values()).map(x=>({...x.info,unlocked:unlocked.some(p=>p.equals(x.obj))})):undefined,count:originals.size,unlocked:unlocked.length,gameState:value(g,'muk','int'),mode,modeName:enumName('CharacterMode',mode),identity:currentIdentity(),modified:modified?{target:modified.id,mode:modified.mode,sources:modified.sources}:null,notice:lastNotice,stats:inGame?stats():{},appliedAbilities:inGame?appliedAbilities():[],casts:casts.slice(-10),mergedArrays:mergedRoots.size,experiencePotion};
}
function setEffects(target,source){A.setRef(target.obj,field(cls('SlaveData'),'Passives'),source.passives);A.setRef(target.obj,field(cls('SlaveData'),'Abilities'),source.abilities);}
function verifyEffects(target,source){return value(target.obj,'Passives').equals(source.passives)&&value(target.obj,'Abilities').equals(source.abilities);}
function refresh(m,active){if(!active.isNull()&&value(game(),'muk','int')===1)call(m,'ejp',[active]);}
function releaseMerged(effects){for(const handle of effects.handles||[]){if(mergedRoots.delete(handle))A.unpin(handle);}}
function mergeEffects(ids){
 const passives=[],abilities=[],seenPassives=new Set(),seenAbilities=new Set();
 for(const id of ids){const source=originals.get(id);
  for(const p of array(source.passives).filter(p=>!p.isNull())){const info=passive(p),key=JSON.stringify([info.title,info.description]);if(!seenPassives.has(key)){seenPassives.add(key);passives.push(p);}}
  for(const p of array(source.abilities).filter(p=>!p.isNull())){const key=objectName(p);if(!seenAbilities.has(key)){seenAbilities.add(key);abilities.push(p);}}
 }
 const effects={handles:[]};
 function allocate(type,items){const result=A.arrayNew(cls(type),items.length);if(result.isNull())throw Error('创建效果列表失败');const handle=A.pin(result,0);effects.handles.push(handle);mergedRoots.add(handle);items.forEach((p,i)=>A.arrayRef(result,result.add(32+i*8),p));return result;}
 try{effects.passives=allocate('SlavePassive',passives);effects.abilities=allocate('AbilityData',abilities);return effects;}
 catch(error){releaseMerged(effects);throw error;}
}
function restore(){
 if(!modified)return {ok:true,changed:false,state:snapshot()};
 const m=manager(), target=originals.get(modified.id);setEffects(target,target);
 if(!verifyEffects(target,target))throw Error('恢复效果失败，请保持工具开启并重试。');
 const active=m.isNull()?NIL:value(m,'ngo');
 if(active.equals(target.obj))refresh(m,active);
 releaseMerged(modified.effects);modified=null;lastNotice='已恢复原始效果';return {ok:true,changed:true,state:snapshot()};
}
function validateTarget(expectedTarget,expectedIdentity){
 const before=snapshot();if(!before.ready)throw Error('请先进入角色。');
 if(before.current.id!==expectedTarget||before.identity!==expectedIdentity)throw Error('当前角色或仆从已变化，请重新查看后再应用。');
 if(!originals.has(expectedTarget))throw Error('当前仆从不在原生目录中。');
 return before;
}
function commitEffects(before,effects,mode,sources){
 const target=originals.get(before.current.id);
 if(modified&&modified.id!==before.current.id)restore();
 const previous=modified,previousSource=previous?previous.effects:target;
 modified={id:before.current.id,mode,sources,effects};modeIdentity=before.identity;casts.length=0;
 try{
  setEffects(target,effects);refresh(manager(),target.obj);
  if(!verifyEffects(target,effects))throw Error('效果回读与选择不一致');
  const after=snapshot();const expected=array(effects.abilities).filter(p=>!p.isNull()).map(objectName).sort();
  if(JSON.stringify([...after.appliedAbilities].sort())!==JSON.stringify(expected))throw Error('主动技能尚未进入战斗控制器');
  if(after.current.id!==before.current.id||after.current.capacity!==before.current.capacity||after.current.species!==before.current.species||after.current.rarity!==before.current.rarity)throw Error('仆从身份校验失败');
  if(previous)releaseMerged(previous.effects);
  lastNotice=mode==='stack'?'多来源效果已叠加并回读验证':'效果已替换并回读验证';return {ok:true,before,after,sources:sources.map(id=>originals.get(id).info.name)};
 }catch(error){
  try{setEffects(target,previousSource);refresh(manager(),target.obj);if(!verifyEffects(target,previousSource))throw Error('原引用未恢复');modified=previous;releaseMerged(effects);}catch(rollback){throw Error('修改未完成且恢复失败，请保持工具开启：'+rollback.message);}
  throw error;
 }
}
function apply(sourceId,expectedTarget,expectedIdentity){
 const before=validateTarget(expectedTarget,expectedIdentity),source=originals.get(sourceId);
 if(!source)throw Error('只能选择当前版本的原生仆从目录。');
 if(sourceId===expectedTarget)return restore();
 return commitEffects(before,source,'replace',[sourceId]);
}
function stack(sourceIds,expectedTarget,expectedIdentity){
 const before=validateTarget(expectedTarget,expectedIdentity);
 if(!Array.isArray(sourceIds)||sourceIds.length<1||sourceIds.length>originals.size||sourceIds.some(id=>typeof id!=='string'||!originals.has(id)))throw Error('请选择原生目录中的叠加来源。');
 const ids=[...new Set([expectedTarget,...sourceIds])];
 if(ids.length<2)throw Error('请至少添加一个其他仆从作为叠加来源。');
 return commitEffects(before,mergeEffects(ids),'stack',ids);
}
function describe(name){
 const c=cls(name), out={name,fields:[],methods:[]}, it=Memory.alloc(8);it.writePointer(NIL);let f,m;
 while(!(f=A.fields(c,it)).isNull())out.fields.push({name:utf(A.fname(f)),type:utf(A.typeName(A.ftype(f))),offset:A.foffset(f),flags:A.fflags(f)});
 it.writePointer(NIL);
 while(!(m=A.methods(c,it)).isNull()){const args=[];for(let i=0;i<A.mcount(m);i++)args.push(utf(A.typeName(A.mparam(m,i))));out.methods.push({name:utf(A.mname(m)),args,ret:utf(A.typeName(A.ret(m))),rva:m.readPointer().sub(module.base).toString()});}
 return out;
}
const pending=[];
let busy=false, nextWatch=0, nextXpWatch=0;
const hook=Interceptor.attach(method(cls('GameManager'),'Update').readPointer(),{onLeave(){
 if(busy)return;
 if(xpPotion.hasChanges()&&Date.now()>nextXpWatch){nextXpWatch=Date.now()+500;busy=true;try{xpPotion.guard();}catch(e){lastNotice='药水自动恢复未完成：'+e.message;}finally{busy=false;}}
 if(modified&&Date.now()>nextWatch){nextWatch=Date.now()+500;busy=true;try{const m=manager();if(m.isNull()||!value(m,'ngo').equals(originals.get(modified.id).obj)||currentIdentity()!==modeIdentity||value(game(),'muk','int')!==1){restore();lastNotice='角色或仆从发生变化，已恢复原效果';}}catch(e){lastNotice='自动恢复失败：'+e.message;}finally{busy=false;}}
 if(pending.length===0)return;
 busy=true;const task=pending.shift();clearTimeout(task.timer);
 try{task.resolve(task.fn());}catch(e){task.reject(e instanceof Error?e:new Error(String(e)));}finally{busy=false;}
}});
const castHook=Interceptor.attach(method(cls('SlaveAbilityController'),'bfi',1).readPointer(),{onEnter(args){
 if(!modified)return;
 try{const index=value(args[0],'lnv','int'),abilities=array(value(args[0],'lno'));if(index>=0&&index<abilities.length)casts.push({ability:objectName(abilities[index]),time:Date.now()});if(casts.length>10)casts.shift();}catch(e){}
}});
function onMain(fn){return new Promise((resolve,reject)=>{const task={fn,resolve,reject,timer:null};task.timer=setTimeout(()=>{const index=pending.indexOf(task);if(index>=0)pending.splice(index,1);reject(new Error('游戏主线程未响应，请返回游戏后重试。'));},7000);pending.push(task);});}
rpc.exports={
 snapshot(full=false){return onMain(()=>snapshot(full));},
 apply(source,target,identity){return onMain(()=>apply(source,target,identity));},
 stack(sources,target,identity){return onMain(()=>stack(sources,target,identity));},
 restore(){return onMain(()=>{xpPotion.restore();return restore();});},
 xppreview(input,identity){return onMain(()=>xpPotion.preview(input,identity));},
 xpapply(token){return onMain(()=>xpPotion.apply(token));},
 xprestore(){return onMain(()=>xpPotion.restore());},
 describe(names){return onMain(()=>names.map(describe));},
 close(){return onMain(()=>{if(modified)restore();xpPotion.close();roots.forEach(h=>A.unpin(h));roots.length=0;mergedRoots.forEach(h=>A.unpin(h));mergedRoots.clear();return {ok:true};}).then(result=>{hook.detach();castHook.detach();return result;});}
};
