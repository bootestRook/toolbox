// 复用当前版本的原生属性计算与格式化，包含强化/增幅，不改动装备。
const statConfigGet=new NativeFunction(M.base.add(0x49A760),'pointer',['pointer','pointer']);
const statInfoGet=new NativeFunction(M.base.add(0x49A500),'pointer',['pointer','pointer','int','pointer']);
const statValueGet=new NativeFunction(M.base.add(0x49A5D0),'pointer',['pointer','pointer','int','float','float','pointer']);
const statModType=new NativeFunction(M.base.add(0x4931E0),'int',['pointer','pointer','pointer']);
const affixAddRate=new NativeFunction(M.base.add(0x4CE020),'float',['pointer','pointer']);
const statContent=new NativeFunction(M.base.add(0x48B430),'pointer',['pointer','pointer','int','float','float','float','float','float','pointer']);
const rangeValue=new NativeFunction(M.base.add(0x542480),'float',['pointer','float','pointer']);

function affixValueModel(uid,kind,index,id,rolls,fixed){
    const e=findEquip(uid),l=affixList(e,kind);
    if(index<0||index>=l.add(0x18).readS32())throw Error('词条位置已变化');
    const q=l.add(0x10).readPointer().add(0x20+index*0x20),level=field(e,'itemLevel');
    if(kind!=='skill'){
        const conf=statConfigGet(A.string(z(id)),NULL);
        if(conf.isNull())throw Error('找不到属性配置');
        const stat=A.string(z(field(conf,'stat'))),info=Memory.alloc(20),value=Memory.alloc(12);
        statInfoGet(info,conf,level,NULL);
        statValueGet(value,conf,level,rolls[0],affixAddRate(q,NULL),NULL);
        const raw=[value.readFloat(),value.add(4).readFloat(),value.add(8).readFloat()];
        const text=array(statContent(callStatic(cls('Idle.Managers.StatManager'),'get_instance'),stat,
            statModType(info,stat,NULL),...raw,0,0,NULL),str);
        const unit=text[1].includes('%')?'%':'',scale=unit?100:1;
        return {fields:[{key:field(conf,'stat'),label:text[0],unit,start:raw[1]*scale,end:raw[2]*scale,
                         value:raw[0]*scale,rollIndex:0}],nativeText:text,nativeDescription:'',rolls};
    }
    if(fixed)return {fields:[],nativeText:[],nativeDescription:previewSkill(uid,index,id,rolls),rolls};
    const conf=skillAffixGet(A.string(z(id)),NULL),dict=field(conf,'affixPara');
    const entries=field(dict,'_entries'),fields=[];
    let rollIndex=0;
    // Entry<string, ValueTuple<...>> 的 64 字节布局已由本版本元数据核对。
    for(let i=0;i<field(dict,'_count');i++){
        const entry=entries.add(0x20+i*64);
        if(entry.readS32()<0||!entry.add(40).readU8())continue;
        if(!entry.add(48).readPointer().isNull())throw Error('此技能存在额外参数运算，无法直接编辑数值');
        if(rollIndex>=rolls.length)throw Error('技能参数数量不一致');
        fields.push({key:str(entry.add(8).readPointer()),label:'',unit:'',
                     start:rangeValue(entry.add(32),0,NULL),end:rangeValue(entry.add(32),1,NULL),
                     value:rangeValue(entry.add(32),rolls[rollIndex],NULL),rollIndex});
        rollIndex++;
    }
    if(fields.length&&fields.length!==rolls.length)throw Error('技能参数数量不一致');
    return {fields,nativeText:[],nativeDescription:fields.length?'':previewSkill(uid,index,id,rolls),rolls};
}
rpc.exports.affixvalues=(uid,kind,index,id,rolls,fixed)=>main(()=>affixValueModel(String(uid),kind,index,String(id),rolls,fixed));
