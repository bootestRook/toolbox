'use strict';
const M=Process.getModuleByName('GameAssembly.dll');

function api(name,ret,args){return new NativeFunction(M.getExportByName('il2cpp_'+name),ret,args);}
const A={domain:api('domain_get','pointer',[]),assemblies:api('domain_get_assemblies','pointer',['pointer','pointer']),image:api('assembly_get_image','pointer',['pointer']),imageName:api('image_get_name','pointer',['pointer']),count:api('image_get_class_count','uint64',['pointer']),cls:api('image_get_class','pointer',['pointer','uint64']),name:api('class_get_name','pointer',['pointer']),ns:api('class_get_namespace','pointer',['pointer']),parent:api('class_get_parent','pointer',['pointer']),method:api('class_get_method_from_name','pointer',['pointer','pointer','int']),field:api('class_get_field_from_name','pointer',['pointer','pointer']),fget:api('field_get_value','void',['pointer','pointer','pointer']),sget:api('field_static_get_value','void',['pointer','pointer']),type:api('field_get_type','pointer',['pointer']),typename:api('type_get_name','pointer',['pointer']),offset:api('field_get_offset','int',['pointer']),string:api('string_new','pointer',['pointer']),invoke:api('runtime_invoke','pointer',['pointer','pointer','pointer','pointer']),unbox:api('object_unbox','pointer',['pointer']),objclass:api('object_get_class','pointer',['pointer']),attach:api('thread_attach','pointer',['pointer'])};
const classes=new Map();
const domain=A.domain();
if(domain.isNull())throw Error('游戏运行时正在初始化');
let n=Memory.alloc(8),asm=A.assemblies(domain,n);
if(asm.isNull())throw Error('游戏程序集正在加载');
for(let i=0;i<n.readU32();i++){const img=A.image(asm.add(i*8).readPointer());if(A.imageName(img).readUtf8String()!=='HotUpdate.dll')continue;for(let j=0;j<Number(A.count(img));j++){const c=A.cls(img,j),name=A.name(c).readUtf8String(),ns=A.ns(c).readUtf8String();if(ns.startsWith('GameCore.HotUpdate'))classes.set(name,c);}}
const z=s=>Memory.allocUtf8String(s);
function cls(n){const c=classes.get(n);if(!c)throw Error('类型不存在: '+n);return c;}
function meth(c,n,k){let p=c;while(!p.isNull()){const m=A.method(p,z(n),k);if(!m.isNull())return m;p=A.parent(p);}throw Error('方法不存在: '+n+'/'+k);}
function str(p){return p.isNull()?'':p.add(20).readUtf16String(p.add(16).readS32());}
const mflags=api('method_get_flags','uint',['pointer','pointer']);
const mparam=api('method_get_param','pointer',['pointer','uint']);
const mreturn=api('method_get_return_type','pointer',['pointer']);
const classFromType=api('class_from_type','pointer',['pointer']);
const valueBox=api('value_box','pointer',['pointer','pointer']);
const classIsEnum=api('class_is_enum','bool',['pointer']);
const nativeMethods=new Map();
function abiType(t){const n=A.typename(t).readUtf8String();if(n==='System.Void')return 'void';if(n==='System.Boolean')return 'bool';if(n==='System.Int32'||classIsEnum(classFromType(t)))return 'int';if(n==='System.UInt32')return 'uint';if(n==='System.Int64')return 'int64';if(n==='System.Single')return 'float';if(n==='System.Double')return 'double';return 'pointer';}
function invoke(c,obj,name,args=[]){
 const m=meth(c,name,args.length),key=m.toString();let info=nativeMethods.get(key);
 if(!info){const retType=mreturn(m),ret=abiType(retType),staticMethod=!!(mflags(m,Memory.alloc(8))&16),pars=args.map((a,i)=>abiType(mparam(m,i)));info={retType,ret,staticMethod,pars,fn:new NativeFunction(m.readPointer(),ret,[...(staticMethod?[]:['pointer']),...pars,'pointer'])};nativeMethods.set(key,info);}
 const values=args.map((a,i)=>{if(a===null)return NULL;if(a instanceof NativePointer)return a;if(typeof a==='boolean')return +a;if(a&&a.string!==undefined)return A.string(z(a.string));if(a&&a.float!==undefined)return a.float;if(a&&a.long!==undefined)return int64(a.long);return a;});
 const r=info.fn(...(info.staticMethod?[]:[obj]),...values,m);
 if(info.ret==='void')return NULL;if(info.ret==='pointer')return r;
 const p=Memory.alloc(8);if(info.ret==='bool')p.writeU8(+r);else if(info.ret==='float')p.writeFloat(r);else if(info.ret==='double')p.writeDouble(r);else if(info.ret==='int64')p.writeS64(r);else p.writeS32(r);return valueBox(classFromType(info.retType),p);
}
function call(obj,name,args=[]){return invoke(A.objclass(obj),obj,name,args);}
function singleton(name){return invoke(cls(name),NULL,'get_Instance');}
function field(obj,name){let c=A.objclass(obj),f=NULL;while(!c.isNull()){f=A.field(c,z(name));if(!f.isNull())break;c=A.parent(c);}if(f.isNull())throw Error('字段不存在 '+name);let t=A.typename(A.type(f)).readUtf8String(),p=Memory.alloc(24);A.fget(obj,f,p);if(t==='System.Int32')return p.readS32();if(t==='System.Int64')return p.readS64().toString();if(t==='System.Single')return p.readFloat();if(t==='System.Boolean')return !!p.readU8();if(t==='System.String')return str(p.readPointer());return p.readPointer();}
function data(obj,n){return field(obj,'<'+n+'>k__BackingField');}
const pending=[];
const objectNew=api('object_new','pointer',['pointer']);
const handleNew=api('gchandle_new','pointer',['pointer','bool']);
const handleFree=api('gchandle_free','void',['pointer']);
const setField=api('field_set_value','void',['pointer','pointer','pointer']);
let gm=NULL,gmHandle=0;
function initGm(){if(!gm.isNull())return;gm=objectNew(cls('WebGm'));gmHandle=handleNew(gm,0);call(gm,'.ctor');let f=A.field(cls('WebGm'),z('_channel')),channel=singleton('WebSocketChannel');setField(gm,f,channel);if(!field(gm,'_channel').equals(channel))throw Error('连接对象校验失败');}
function gmMessage(message){initGm();call(gm,'ProcessMessage',[{string:JSON.stringify(message)}]);}
let listener=Interceptor.attach(meth(cls('HotUpdateCaller'),'Update',0).readPointer(),{onEnter(){while(pending.length){const q=pending.shift();try{q.resolve(q.fn());}catch(e){q.reject(e);}}if(typeof lockTick==='function')lockTick();}});
function main(fn){return new Promise((resolve,reject)=>{const q={fn,resolve,reject};pending.push(q);setTimeout(()=>{const i=pending.indexOf(q);if(i>=0){pending.splice(i,1);reject(Error('游戏主线程等待超时，请回到游戏'));}},5000);});}
rpc.exports={};
