'use strict';
const NIL=ptr(0),mod=Process.getModuleByName('GameAssembly.dll');
const api=(n,r,a)=>new NativeFunction(mod.getExportByName('il2cpp_'+n),r,a);
const A={domain:api('domain_get','pointer',[]),assemblies:api('domain_get_assemblies','pointer',['pointer','pointer']),image:api('assembly_get_image','pointer',['pointer']),imageName:api('image_get_name','pointer',['pointer']),cls:api('class_from_name','pointer',['pointer','pointer','pointer']),objectClass:api('object_get_class','pointer',['pointer']),method:api('class_get_method_from_name','pointer',['pointer','pointer','int']),field:api('class_get_field_from_name','pointer',['pointer','pointer']),get:api('field_get_value','void',['pointer','pointer','pointer']),getStatic:api('field_static_get_value','void',['pointer','pointer']),set:api('field_set_value','void',['pointer','pointer','pointer']),setRef:api('field_set_value_object','void',['pointer','pointer','pointer']),invoke:api('runtime_invoke','pointer',['pointer','pointer','pointer','pointer']),unbox:api('object_unbox','pointer',['pointer']),chars:api('string_chars','pointer',['pointer']),strlen:api('string_length','int',['pointer']),newString:api('string_new','pointer',['pointer']),arrayLength:api('array_length','uint64',['pointer']),arrayNew:api('array_new','pointer',['pointer','uint64']),fields:api('class_get_fields','pointer',['pointer','pointer']),fname:api('field_get_name','pointer',['pointer']),flags:api('field_get_flags','uint',['pointer']),offset:api('field_get_offset','int',['pointer']),size:api('class_value_size','int',['pointer','pointer']),pin:api('gchandle_new','pointer',['pointer','bool']),unpin:api('gchandle_free','void',['pointer']),objectNew:api('object_new','pointer',['pointer'])};
const images=new Map(),classes=new Map(),methods=new Map(),fields=new Map();
const sz=Memory.alloc(8),asms=A.assemblies(A.domain(),sz);
for(let i=0;i<sz.readU32();i++){const im=A.image(asms.add(i*8).readPointer());images.set(A.imageName(im).readUtf8String(),im);}
function cls(n,ns='',im='Assembly-CSharp.dll'){const k=[im,ns,n].join(':');if(!classes.has(k)){const c=A.cls(images.get(im),Memory.allocUtf8String(ns),Memory.allocUtf8String(n));if(c.isNull())throw Error('缺少游戏类型：'+n);classes.set(k,c);}return classes.get(k);}
function method(c,n,len=0){const k=[c,n,len].join(':');if(!methods.has(k)){const m=A.method(c,Memory.allocUtf8String(n),len);if(m.isNull())throw Error('缺少游戏方法：'+n);methods.set(k,m);}return methods.get(k);}
function field(c,n){const k=c+':'+n;if(!fields.has(k)){const f=A.field(c,Memory.allocUtf8String(n));if(f.isNull())throw Error('缺少游戏字段：'+n);fields.set(k,f);}return fields.get(k);}
function read(p,n,t='pointer',c=null){const b=Memory.alloc(128),f=field(c||A.objectClass(p),n);p.isNull()?A.getStatic(f,b):A.get(p,f,b);return t==='buffer'?b:t==='int'?b.readS32():t==='float'?b.readFloat():t==='bool'?!!b.readU8():t==='long'?Number(b.readS64().toString()):b.readPointer();}
function call(p,n,args=[],c=null){const ex=Memory.alloc(8),argv=args.length?Memory.alloc(args.length*8):NIL;ex.writePointer(NIL);args.forEach((v,i)=>argv.add(i*8).writePointer(v));const r=A.invoke(method(c||A.objectClass(p),n,args.length),p,argv,ex);if(!ex.readPointer().isNull())throw Error('游戏接口未完成：'+n);return r;}
const staticCall=(c,n,args=[])=>call(NIL,n,args,cls(c));
const str=p=>p.isNull()?'':A.chars(p).readUtf16String(A.strlen(p));
const s=v=>A.newString(Memory.allocUtf8String(v));
const i=n=>{const b=Memory.alloc(4);b.writeS32(n);return b;};
const f=n=>{const b=Memory.alloc(4);b.writeFloat(n);return b;};
const l=n=>{const b=Memory.alloc(8);b.writeS64(n);return b;};
const un=(p,t='int')=>t==='bool'?!!A.unbox(p).readU8():t==='double'?A.unbox(p).readDouble():t==='float'?A.unbox(p).readFloat():t==='long'?Number(A.unbox(p).readS64().toString()):A.unbox(p).readS32();
const singleton=(n,k)=>read(NIL,k,'pointer',cls(n));
const game=()=>singleton('GameManager','<mue>k__BackingField');
const save=()=>singleton('SaveSystem','<ncs>k__BackingField');
const inv=()=>singleton('Inventory','<npr>k__BackingField');
const equip=()=>singleton('EquipmentManager','<moj>k__BackingField');
const slaves=()=>singleton('SlaveManager','<ngk>k__BackingField');
const loot=()=>singleton('LootManager','<mza>k__BackingField');
const pd=()=>singleton('PlayerData','<nup>k__BackingField');
const UC=cls('Object','UnityEngine','UnityEngine.CoreModule.dll');
const TC=cls('Time','UnityEngine','UnityEngine.CoreModule.dll');
const CC=cls('Character'),PC=cls('Player'),GC=cls('GameManager');
const objectId=p=>str(call(p,'get_name',[],UC));
function arr(p,kind='pointer',stride=8){if(p.isNull())return [];const n=Number(A.arrayLength(p));if(n>10000)throw Error('目录长度异常');return Array.from({length:n},(_,j)=>kind==='int'?p.add(32+j*stride).readS32():kind==='raw'?p.add(32+j*stride):p.add(32+j*8).readPointer());}
function list(p,kind='pointer'){if(p.isNull())return [];return arr(read(p,'_items'),kind,kind==='int'?4:8).slice(0,read(p,'_size','int'));}
function dictValues(p,type){const vs=call(p,'get_Values'),n=un(call(vs,'get_Count'));if(n>10000)throw Error('目录长度异常');const a=A.arrayNew(cls(type),n);call(vs,'CopyTo',[a,i(0)]);return arr(a);}
function enums(name){const c=cls(name),it=Memory.alloc(8),out=[];it.writePointer(NIL);let x;while(!(x=A.fields(c,it)).isNull()){if(!(A.flags(x)&16))continue;const b=Memory.alloc(8);A.getStatic(x,b);out.push({key:x?A.fname(x).readUtf8String():'',id:b.readS32()});}return out;}
function context(){const g=game(),ss=save(),mode=ss.isNull()?-1:read(ss,'<nct>k__BackingField','int'),slot=ss.isNull()?-1:read(ss,'<ncu>k__BackingField','int'),p=g.isNull()?NIL:call(g,'dih'),ready=!g.isNull()&&read(g,'muk','int')===1&&!p.isNull();return {g,ss,p,mode,slot,ready:ready&&mode===0,identity:[p,mode,slot].join(':')};}
function guard(identity){const c=context();if(!c.ready)throw Error(c.mode===1?'当前是在线角色；请切换到离线角色。':'请先进入离线角色。');if(identity&&identity!==c.identity)throw Error('角色已变化，请刷新后重新操作。');return c;}
const OF=cls('ObscuredFloat','CodeStage.AntiCheat.ObscuredTypes','ACTk.Runtime.dll');
const ofCtor=method(OF,'.ctor',1),ofMake=new NativeFunction(ofCtor.readPointer(),'void',['pointer','float','pointer']);
const ofDecode=(()=>{const ms=api('class_get_methods','pointer',['pointer','pointer']),mn=api('method_get_name','pointer',['pointer']),rt=api('method_get_return_type','pointer',['pointer']),tn=api('type_get_name','pointer',['pointer']),it=Memory.alloc(8);it.writePointer(NIL);let m;while(!(m=ms(OF,it)).isNull())if(mn(m).readUtf8String()==='op_Implicit'&&tn(rt(m)).readUtf8String()==='System.Single')return new NativeFunction(m.readPointer(),'float',['pointer','pointer']);throw Error('浮点接口缺失');})();
const of=p=>ofDecode(p,NIL);
const modifierSize=A.size(cls('StatModifier'),Memory.alloc(4));
if(modifierSize!==28)throw Error('词条结构与适配版本不符。');
const readMods=p=>arr(p,'raw',28).map((m,index)=>({index,stat:m.readS32(),type:m.add(4).readS32(),value:of(m.add(8))}));
let pending=null,runtimeReady=false;
function main(fn){return new Promise((resolve,reject)=>{if(pending)return reject(Error('上一项操作尚未完成'));const task={fn,resolve,reject,timer:null};task.timer=setTimeout(()=>{if(pending===task){pending=null;reject(Error('游戏主线程未响应，请返回游戏窗口。'));}},8000);pending=task;});}
const updateHook=Interceptor.attach(method(GC,'Update').readPointer(),{onLeave(){if(runtimeReady)tick();if(!pending)return;const task=pending;pending=null;clearTimeout(task.timer);try{task.resolve(task.fn());}catch(e){task.reject(e);}}});
