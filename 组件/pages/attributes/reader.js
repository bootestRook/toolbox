'use strict';
const NIL=ptr(0), mod=Process.getModuleByName('GameAssembly.dll');
const api=(n,r,a)=>new NativeFunction(mod.getExportByName('il2cpp_'+n),r,a);
const A={
 domain:api('domain_get','pointer',[]),assemblies:api('domain_get_assemblies','pointer',['pointer','pointer']),
 image:api('assembly_get_image','pointer',['pointer']),imageName:api('image_get_name','pointer',['pointer']),
 cls:api('class_from_name','pointer',['pointer','pointer','pointer']),objectClass:api('object_get_class','pointer',['pointer']),
 method:api('class_get_method_from_name','pointer',['pointer','pointer','int']),field:api('class_get_field_from_name','pointer',['pointer','pointer']),
 get:api('field_get_value','void',['pointer','pointer','pointer']),getStatic:api('field_static_get_value','void',['pointer','pointer']),
 invoke:api('runtime_invoke','pointer',['pointer','pointer','pointer','pointer']),unbox:api('object_unbox','pointer',['pointer']),
 chars:api('string_chars','pointer',['pointer']),strlen:api('string_length','int',['pointer'])
};
const images=new Map(),classCache=new Map(),methodCache=new Map(),fieldCache=new Map();
const size=Memory.alloc(8),asms=A.assemblies(A.domain(),size);
for(let i=0;i<size.readU32();i++){const im=A.image(asms.add(i*8).readPointer());images.set(A.imageName(im).readUtf8String(),im);}
function cls(name,ns='',assembly='Assembly-CSharp.dll'){
 const key=[assembly,ns,name].join(':');if(classCache.has(key))return classCache.get(key);
 const im=images.get(assembly);if(!im)throw Error('游戏程序集不匹配。');
 const c=A.cls(im,Memory.allocUtf8String(ns),Memory.allocUtf8String(name));
 if(c.isNull())throw Error('游戏类型不匹配，请核对版本。');classCache.set(key,c);return c;
}
function method(c,name,count=0){
 const key=[c,name,count].join(':');if(!methodCache.has(key)){
  const m=A.method(c,Memory.allocUtf8String(name),count);if(m.isNull())throw Error('技能接口不匹配，请核对版本。');methodCache.set(key,m);
 }return methodCache.get(key);
}
function field(c,name){
 const key=c+':'+name;if(!fieldCache.has(key)){
  const f=A.field(c,Memory.allocUtf8String(name));if(f.isNull())throw Error('技能字段不匹配，请核对版本。');fieldCache.set(key,f);
 }return fieldCache.get(key);
}
function read(obj,name,kind='pointer',c=null){
 const b=Memory.alloc(128),f=field(c||A.objectClass(obj),name);
 obj.isNull()?A.getStatic(f,b):A.get(obj,f,b);
 return kind==='buffer'?b:kind==='int'?b.readS32():kind==='float'?b.readFloat():b.readPointer();
}
function call(obj,name,args=[],c=null){
 const argv=args.length?Memory.alloc(args.length*8):NIL,ex=Memory.alloc(8);ex.writePointer(NIL);
 args.forEach((p,i)=>argv.add(i*8).writePointer(p));
 const result=A.invoke(method(c||A.objectClass(obj),name,args.length),obj,argv,ex);
 if(!ex.readPointer().isNull())throw Error('技能计算未完成，请刷新后重试。');return result;
}
const str=p=>p.isNull()?'':A.chars(p).readUtf16String(A.strlen(p));
const i32=n=>{const p=Memory.alloc(4);p.writeS32(n);return p;};
const f32=n=>{const p=Memory.alloc(4);p.writeFloat(n);return p;};
const GC=cls('GameManager'),SC=cls('SaveSystem'),LC=cls('LeveledFloat'),AC=cls('AbilityData');
const UC=cls('Object','UnityEngine','UnityEngine.CoreModule.dll');
const wkInfo=method(LC,'wm',1),wk=new NativeFunction(wkInfo.readPointer(),'float',['pointer','int','pointer']);
const SLOT_FIELDS=['<lmm>k__BackingField','<lmn>k__BackingField','<lmo>k__BackingField','<lmp>k__BackingField'];
function context(){
 const g=read(NIL,'<mue>k__BackingField','pointer',GC),s=read(NIL,'<ncs>k__BackingField','pointer',SC);
 const mode=s.isNull()?null:read(s,'<nct>k__BackingField','int');
 const profile=s.isNull()?null:read(s,'<ncu>k__BackingField','int');
 const state=g.isNull()?null:read(g,'muk','int');
 const p=g.isNull()?NIL:call(g,'dih'),ctrl=p.isNull()?NIL:read(p,'ntl');
 return {p,ctrl,mode,profile,state,ready:state===1&&!p.isNull()&&!ctrl.isNull(),identity:[p,ctrl,mode,profile].join(':')};
}
function slotObject(c,slot){
 if(!Number.isInteger(slot)||slot<0||slot>3||!c.ready)throw Error('请进入角色并重新读取技能。');
 return read(c.ctrl,SLOT_FIELDS[slot]);
}
function objectId(a){return str(call(a,'get_name',[],UC));}
function finalCost(c,a){return Number(A.unbox(call(c.ctrl,'bdg',[a])).readS64().toString());}
function evaluatedCost(c,a,input){return Number(A.unbox(call(c.ctrl,'bda',[a,f32(input)])).readS64().toString());}
function row(c,slot){
 const a=slotObject(c,slot);if(a.isNull())return {slot,empty:true};
 const level=A.unbox(call(c.ctrl,'bcu',[a])).readS32(),curve=read(a,'ManaCost','buffer');
 return {slot,id:objectId(a),name:str(call(a,'sp')),level,configured:wk(curve,level,wkInfo),final:finalCost(c,a)};
}
