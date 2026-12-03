'use strict';
const M=Process.getModuleByName('GameAssembly.dll');
function api(n,r,a){return new NativeFunction(M.getExportByName('il2cpp_'+n),r,a);}
const A={domain:api('domain_get','pointer',[]),assemblies:api('domain_get_assemblies','pointer',['pointer','pointer']),image:api('assembly_get_image','pointer',['pointer']),imageName:api('image_get_name','pointer',['pointer']),count:api('image_get_class_count','uint64',['pointer']),cls:api('image_get_class','pointer',['pointer','uint64']),name:api('class_get_name','pointer',['pointer']),ns:api('class_get_namespace','pointer',['pointer']),parent:api('class_get_parent','pointer',['pointer']),method:api('class_get_method_from_name','pointer',['pointer','pointer','int']),field:api('class_get_field_from_name','pointer',['pointer','pointer']),fget:api('field_get_value','void',['pointer','pointer','pointer']),type:api('field_get_type','pointer',['pointer']),typename:api('type_get_name','pointer',['pointer']),string:api('string_new','pointer',['pointer']),attach:api('thread_attach','pointer',['pointer'])};
const classes=new Map(), z=s=>Memory.allocUtf8String(s), domain=A.domain(); A.attach(domain);
let n=Memory.alloc(8), asm=A.assemblies(domain,n);
for(let i=0;i<n.readU32();i++){const img=A.image(asm.add(i*8).readPointer());if(A.imageName(img).readUtf8String()!=='Assembly-CSharp.dll')continue;for(let j=0;j<Number(A.count(img));j++){const c=A.cls(img,j), key=A.ns(c).readUtf8String()+'.'+A.name(c).readUtf8String();classes.set(key,c);}}
function cls(n){const c=classes.get(n);if(!c)throw Error('class '+n);return c;}
function meth(c,n,k){let p=c;while(!p.isNull()){const m=A.method(p,z(n),k);if(!m.isNull())return m;p=A.parent(p);}throw Error('method '+n+'/'+k);}
function callStatic(c,n){let m=meth(c,n,0);return new NativeFunction(m.readPointer(),'pointer',['pointer'])(m);}
function str(p){return p.isNull()?'':p.add(20).readUtf16String(p.add(16).readS32());}
function field(o,n){let c=api('object_get_class','pointer',['pointer'])(o);while(!c.isNull()){let f=A.field(c,z(n));if(!f.isNull()){let t=A.typename(A.type(f)).readUtf8String(),p=Memory.alloc(16);A.fget(o,f,p);if(t==='System.Int32'||t.endsWith('E_RankType'))return p.readS32();if(t==='System.Int64')return p.readS64().toString();if(t==='System.String')return str(p.readPointer());return p.readPointer();}c=A.parent(c);}throw Error('field '+n);}
function list(l,fn){if(l.isNull())return [];let a=l.add(0x10).readPointer(),size=l.add(0x18).readS32(),out=[];for(let i=0;i<Math.min(size,1000);i++)out.push(fn(a.add(0x20+i*8).readPointer(),i));return out;}
function array(a,fn){if(a.isNull())return [];let n=Number(a.add(0x18).readU64());let out=[];for(let i=0;i<Math.min(n,1000);i++)out.push(fn(a.add(0x20+i*8).readPointer(),i));return out;}
function stringList(l){return list(l,p=>str(p));}
function affixes(l){if(l.isNull())return [];let a=l.add(0x10).readPointer(),n=l.add(0x18).readS32(),out=[];for(let i=0;i<Math.min(n,100);i++){let q=a.add(0x20+i*0x20),v=q.add(0x10).readPointer(),values=[];if(!v.isNull()){let size=Number(v.add(0x18).readU64());for(let j=0;j<Math.min(size,8);j++)values.push(v.add(0x20+j*4).readFloat());}out.push({id:str(q.readPointer()),type:q.add(8).readU8(),roll:values});}return out;}
function item(o){return {id:field(o,'itemID'),amount:field(o,'amount')};}
function equipment(o){return {uid:field(o,'UID'),id:field(o,'itemID'),level:field(o,'itemLevel'),rank:field(o,'itemRank'),holder:field(o,'holderUID'),mediums:array(field(o,'mediumIDArray'),p=>str(p)),basic:affixes(field(o,'<basicAffixInfos>k__BackingField')),main:affixes(field(o,'<mainAffixInfos>k__BackingField')),addition:affixes(field(o,'<additionAffixInfos>k__BackingField')),skill:affixes(field(o,'<skillAffixInfos>k__BackingField'))};}
const rankFn=new NativeFunction(M.base.add(0x4B65B0),'int',['pointer','pointer']);
// 原生 roleTalentGetRate 每个品阶均有三次生成机会；List 容量只是存储空间。
function talentSlots(l){return l.isNull()?0:3;}
function character(o){const talents=field(o,'talentSkillList');return {uid:field(o,'UID'),id:field(o,'characterID'),name:field(o,'nickName'),level:field(o,'_level'),rank:rankFn(o,NULL),equipment:array(field(o,'equipmentList'),p=>str(p)),talents:stringList(talents),talentSlots:talentSlots(talents)};}
function state(){let save=callStatic(cls('.SaveDataManager'),'get_instance');if(save.isNull())return null;let u=field(save,'currentUserData');if(u.isNull())return null;let inv=field(u,'inventoryData'),role=field(u,'roleData'),team=field(u,'teamData');if(inv.isNull()||role.isNull()||team.isNull())return null;let chosen=field(team,'selectedTeamId'),teamArray=field(team,'teamsArray'+(chosen+1));return {save,u,inv,role,team,slot:field(save,'currentUserDataSlot'),chosen,teamIds:array(teamArray,p=>str(p)).filter(Boolean)};}
function snap(){let speed=gameSpeed.read(),s=state();if(!s)return {loaded:false,speed};let i=s.inv;return {loaded:true,speed,slot:s.slot,saveIdentity:s.u.toString(),currency:list(field(i,'currencyList'),item),materials:list(field(i,'materialsList'),item),drawings:list(field(i,'drawingsList'),item),pills:list(field(i,'pillList'),item),others:list(field(i,'otherItemList'),item),gongs:list(field(i,'gongList'),item),equipment:list(field(i,'equipmentList'),equipment),characters:list(field(s.role,'characterDataList'),character),teamIds:s.teamIds};}
const setItem=new NativeFunction(M.base.add(0x45F2C0),'void',['pointer','pointer','int64','bool','int','pointer']);
const getItem=new NativeFunction(M.base.add(0x45C7E0),'pointer',['pointer','pointer','pointer']);
const setAmount=new NativeFunction(M.base.add(0x4B93D0),'pointer',['pointer','int64','bool','pointer']);
const updateStats=new NativeFunction(M.base.add(0x4B4D50),'pointer',['pointer','bool','bool','pointer']);
const updateEquip=new NativeFunction(M.base.add(0x4D2A20),'void',['pointer','bool','pointer']);
const barrier=api('gc_wbarrier_set_field','void',['pointer','pointer','pointer']);
const objectNew=api('object_new','pointer',['pointer']);
const corlib=api('get_corlib','pointer',[]);
const classFromName=api('class_from_name','pointer',['pointer','pointer','pointer']);
const arrayNew=api('array_new','pointer',['pointer','uint64']);
const gongGet=new NativeFunction(M.base.add(0x4A0D60),'pointer',['pointer','pointer']);
const gongCtor=new NativeFunction(M.base.add(0x4D4790),'void',['pointer','pointer']);
const gongInit=new NativeFunction(M.base.add(0x4D46B0),'pointer',['pointer','pointer','int64','pointer']);
const setGong=new NativeFunction(M.base.add(0x45EEE0),'void',['pointer','pointer','int64','int','pointer']);
const destroyGong=new NativeFunction(M.base.add(0x459B30),'bool',['pointer','pointer','int64','pointer']);
const createEquipment=new NativeFunction(M.base.add(0x4669E0),'pointer',['pointer','pointer','int','int','pointer','pointer']);
const addEquipment=new NativeFunction(M.base.add(0x459100),'void',['pointer','pointer','int','pointer']);
const removeEquipment=new NativeFunction(M.base.add(0x45A270),'bool',['pointer','pointer','int','pointer']);
const locks=new Map(),pending=[];
const hook=Interceptor.attach(M.base.add(0x46C9A0),{onEnter(args){gameSpeed.tick(args[0]);while(pending.length){let q=pending.shift();try{q.resolve(q.fn());}catch(e){q.reject(e);}}for(let [id,lock] of locks){try{let s=state();if(!s||s.u.toString()!==lock.save){locks.clear();break;}let d=callStatic(cls('Idle.Managers.DataManager'),'get_instance'),o=getItem(d,A.string(z(id)),NULL);if(!o.isNull()&&field(o,'amount')!==lock.amount)setAmount(o,int64(lock.amount),1,NULL);}catch(e){locks.delete(id);}}}});
function main(fn){return new Promise((resolve,reject)=>{let q={fn,resolve,reject};pending.push(q);setTimeout(()=>{let i=pending.indexOf(q);if(i>=0){pending.splice(i,1);reject(Error('请返回游戏界面后重试'));}},5000);});}
function numberString(v){let n=BigInt(v);if(n<0n||n>9223372036854775807n)throw Error('数量超出游戏 64 位非负数范围');return n.toString();}
function setItemAction(id,amount,cover){let s=state();if(!s)throw Error('尚未进入存档');let d=callStatic(cls('Idle.Managers.DataManager'),'get_instance');let n=numberString(amount);setItem(d,A.string(z(id)),int64(n),cover?1:0,0,NULL);let o=getItem(d,A.string(z(id)),NULL);return o.isNull()?null:item(o);}
function addGongAction(id,amount){let s=state();if(!s)throw Error('尚未进入存档');let n=numberString(amount),before=list(field(s.inv,'gongList'),p=>p).find(p=>field(p,'itemID')===id);if(before){let b=BigInt(field(before,'amount'));if(b+BigInt(n)>9223372036854775807n)throw Error('功法数量超出范围');setAmount(before,int64(n),0,NULL);return item(before);}let config=gongGet(A.string(z(id)),NULL);if(config.isNull())throw Error('游戏中没有该功法配置');let gong=objectNew(cls('Idle.Datas.Gong'));gongCtor(gong,NULL);gongInit(gong,config,int64(1),NULL);let d=callStatic(cls('Idle.Managers.DataManager'),'get_instance');setGong(d,gong,int64(n),0,NULL);let after=list(field(s.inv,'gongList'),p=>p).find(p=>field(p,'itemID')===id);return after?item(after):null;}
function setGongAmountAction(id,amount){let s=state();if(!s)throw Error('尚未进入存档');let n=numberString(amount),o=list(field(s.inv,'gongList'),p=>p).find(p=>field(p,'itemID')===id);if(!o)throw Error('当前没有该功法');setAmount(o,int64(n),1,NULL);return item(o);}
function removeGongAction(id){let s=state();if(!s)throw Error('尚未进入存档');let o=list(field(s.inv,'gongList'),p=>p).find(p=>field(p,'itemID')===id);if(!o)throw Error('当前没有该功法');let d=callStatic(cls('Idle.Managers.DataManager'),'get_instance');return !!destroyGong(d,o,int64(field(o,'amount')),NULL);}
function equipmentManager(){let p=callStatic(cls('Idle.Managers.EquipmentManager'),'get_instance');if(p.isNull())throw Error('装备管理器尚未初始化');return p;}
function addEquipmentAction(id,rank,level,count){let s=state();if(!s)throw Error('尚未进入存档');let mgr=equipmentManager(),d=callStatic(cls('Idle.Managers.DataManager'),'get_instance');let stringClass=classFromName(corlib(),z('System'),z('String'));let empty=arrayNew(stringClass,0),out=[];for(let i=0;i<count;i++){let e=createEquipment(mgr,A.string(z(id)),rank,level,empty,NULL);if(e.isNull())throw Error('游戏没有创建该装备');addEquipment(d,e,0,NULL);out.push(equipment(e));}return out;}
function removeEquipmentAction(uid){let e=findEquip(uid),d=callStatic(cls('Idle.Managers.DataManager'),'get_instance');return !!removeEquipment(d,e,0,NULL);}
function findChar(uid){let s=state();if(!s)throw Error('尚未进入存档');let o=list(field(s.role,'characterDataList'),p=>p).find(p=>field(p,'UID')===uid);if(!o)throw Error('角色已变化');return o;}
function findEquip(uid){let s=state();if(!s)throw Error('尚未进入存档');let o=list(field(s.inv,'equipmentList'),p=>p).find(p=>field(p,'UID')===uid);if(!o)throw Error('装备已变化');return o;}
function writeTalentList(o,ids){
  if(ids.length>3||new Set(ids).size!==ids.length)throw Error('天赋最多三个且不得重复');
  const l=field(o,'talentSkillList');
  if(l.isNull())throw Error('角色天赋列表尚未初始化，请重新读取角色');
  let a=l.add(0x10).readPointer(),size=l.add(0x18).readS32();
  if(a.isNull()||Number(a.add(0x18).readU64())<ids.length){
    const stringClass=classFromName(corlib(),z('System'),z('String'));
    a=arrayNew(stringClass,3);
    if(a.isNull())throw Error('无法分配天赋槽位，请重试');
    barrier(l,l.add(0x10),a);
    size=0;
  }
  for(let j=0;j<ids.length;j++){const p=A.string(z(ids[j]));barrier(a,a.add(0x20+j*8),p);}
  for(let j=ids.length;j<size;j++)barrier(a,a.add(0x20+j*8),NULL);
  l.add(0x18).writeS32(ids.length);l.add(0x1c).writeS32(l.add(0x1c).readS32()+1);
  updateStats(o,1,1,NULL);return stringList(l);
}
function affixList(e,kind){let map={basic:'<basicAffixInfos>k__BackingField',main:'<mainAffixInfos>k__BackingField',addition:'<additionAffixInfos>k__BackingField',skill:'<skillAffixInfos>k__BackingField'};if(!map[kind])throw Error('词缀类型错误');return field(e,map[kind]);}
// 与游戏装备提示窗相同的只读描述路径；临时结构不写入装备或存档。
const skillAffixGet=new NativeFunction(M.base.add(0x49A090),'pointer',['pointer','pointer']);
const skillGet=new NativeFunction(M.base.add(0x4BEBF0),'pointer',['pointer','pointer']);
const skillDescribe=new NativeFunction(M.base.add(0x4BCCC0),'pointer',['pointer','pointer','int','float','pointer']);
const firstRealRoll=new NativeFunction(M.base.add(0x4CDC70),'float',['pointer','pointer']);
const localize=new NativeFunction(M.base.add(0x53FC00),'pointer',['pointer','pointer']);
function previewSkill(uid,index,id,rolls){
    const e=findEquip(uid),l=affixList(e,'skill'),n=l.add(0x18).readS32();
    if(index<0||index>=n)throw Error('词缀位置无效');
    const conf=skillAffixGet(A.string(z(id)),NULL);
    if(conf.isNull())throw Error('找不到技能配置');
    const explicit=field(conf,'skillDes');
    if(explicit.trim())return str(localize(A.string(z(explicit)),NULL));
    const skill=skillGet(A.string(z(field(conf,'skillId'))),NULL);
    if(skill.isNull())throw Error('找不到技能效果');
    const q=l.add(0x10).readPointer().add(0x20+index*0x20),temp=Memory.alloc(0x20);
    temp.writeByteArray(q.readByteArray(0x20));
    const values=arrayNew(classFromName(corlib(),z('System'),z('Single')),rolls.length);
    for(let i=0;i<rolls.length;i++)values.add(0x20+i*4).writeFloat(rolls[i]);
    temp.add(0x10).writePointer(values);
    return str(skillDescribe(skill,NULL,field(e,'itemLevel'),firstRealRoll(temp,NULL),NULL));
}
function changeAffix(e,kind,index,id,roll,change,expected){
    if(JSON.stringify(equipment(e))!==JSON.stringify(expected))throw Error('装备数据刚刚发生变化，请重新选择后再应用');
    const l=affixList(e,kind),a=l.add(0x10).readPointer(),size=l.add(0x18).readS32();
    if(index<0||index>=size)throw Error('词缀位置无效');
    const q=a.add(0x20+index*0x20),old=str(q.readPointer()),type=q.add(8).readU8(),r=q.add(0x10).readPointer();
    if(r.isNull())throw Error('词缀数值缺失');
    const vals=Array.isArray(roll)?roll:[roll];
    if(vals.length!==Number(r.add(0x18).readU64()))throw Error('数值数量不符');
    const all=field(e,'allAffixInfos'),allA=all.add(0x10).readPointer(),allN=all.add(0x18).readS32(),hits=[];
    for(let j=0;j<allN;j++){
        const v=allA.add(0x20+j*0x20);
        if(str(v.readPointer())===old&&v.add(8).readU8()===type)hits.push(v);
    }
    if(hits.length!==1)throw Error('装备词缀结构不唯一，不能安全修改');
    let mediumArray=null,mediumCell=null,mediumValue=null,oldMedium=null;
    if(change){
        mediumArray=field(e,'mediumIDArray');
        if(kind!=='skill'||mediumArray.isNull()||change.slot<0||change.slot>=Number(mediumArray.add(0x18).readU64()))
            throw Error('技能来源槽位无效');
        mediumCell=mediumArray.add(0x20+change.slot*8);
        oldMedium=mediumCell.readPointer();
        if(str(oldMedium)!==change.before)throw Error('技能来源已变化，请重新读取装备');
        mediumValue=A.string(z(change.after));
    }
    const np=A.string(z(id));
    const targets=[{owner:a,cell:q},{owner:allA,cell:hits[0]}].map(t=>{
        const rv=t.cell.add(0x10).readPointer();
        if(rv.isNull()||Number(rv.add(0x18).readU64())!==vals.length)throw Error('完整词缀列表数值结构不符');
        return {...t,rv,oldId:t.cell.readPointer(),oldRoll:vals.map((_,i)=>rv.add(0x20+i*4).readFloat())};
    });
    try{
        if(change)barrier(mediumArray,mediumCell,mediumValue);
        for(const t of targets){
            barrier(t.owner,t.cell,np);
            vals.forEach((v,i)=>t.rv.add(0x20+i*4).writeFloat(Number(v)));
        }
        updateEquip(e,1,NULL);
    }catch(error){
        if(change)barrier(mediumArray,mediumCell,oldMedium);
        for(const t of targets){
            barrier(t.owner,t.cell,t.oldId);
            t.oldRoll.forEach((v,i)=>t.rv.add(0x20+i*4).writeFloat(v));
        }
        updateEquip(e,1,NULL);
        throw error;
    }
    const holder=field(e,'holderUID');
    if(holder){try{updateStats(findChar(holder),1,1,NULL);}catch(_){}}
    return equipment(e);
}
rpc.exports={skillpreview(uid,index,id,rolls){return main(()=>previewSkill(String(uid),index,String(id),rolls));},snapshot(){return main(snap);},setitem(id,amount,cover){return main(()=>setItemAction(String(id),String(amount),cover));},addgong(id,amount){return main(()=>addGongAction(String(id),String(amount)));},setgongamount(id,amount){return main(()=>setGongAmountAction(String(id),String(amount)));},removegong(id){return main(()=>removeGongAction(String(id)));},addequipment(id,rank,level,count){return main(()=>addEquipmentAction(String(id),rank,level,count));},removeequipment(uid){return main(()=>removeEquipmentAction(String(uid)));},lock(id,amount){return main(()=>{let s=state();if(!s)throw Error('尚未进入存档');let n=numberString(amount),r=setItemAction(String(id),n,true);locks.set(String(id),{amount:n,save:s.u.toString()});return r;});},unlock(id){locks.delete(String(id));return true;},talent(uid,ids){return main(()=>writeTalentList(findChar(String(uid)),ids));},affix(uid,kind,index,id,roll,change,expected){return main(()=>changeAffix(findEquip(String(uid)),kind,index,String(id),roll,change,expected));},shutdown(){return main(()=>{gameSpeed.restore();locks.clear();hook.detach();return true;});}};
