"""游戏实际数值、单位、合法范围与内部比例之间的转换。"""
import copy
import math
import re

PRECISION=4
TOLERANCE=0.5*10**-PRECISION
TOKEN=re.compile(r'\(#_RollValueRate:([-+\d.]+)(_%|)\)')


def number(value):
    return f'{value:.{PRECISION}f}'.rstrip('0').rstrip('.') or '0'


def value_text(field):
    return number(field['value'])+field['unit']


def prepare_model(raw,affix):
    model=copy.deepcopy(raw)
    model['template']=affix.get('description','')
    model['name']=affix['name']
    model['bindings']=[]
    tokens=list(TOKEN.finditer(model['template']))
    used=set()
    if not model['nativeText']:
        for n,f in enumerate(model['fields']):
            f['label']=f'参数 {n+1}'
            # 部分原版说明的常数已过时；单参数技能仍由唯一的效果变量对应，范围以运行时为准。
            matching=list(enumerate(tokens)) if len(model['fields'])==1 and len(tokens)==1 else [
                (i,t) for i,t in enumerate(tokens) if math.isclose(float(t[1]),f['end'],rel_tol=1e-5,abs_tol=1e-6)]
            if matching and all(t[2]=='_%' for _,t in matching):
                f['unit']='%'
                for key in ('start','end','value'):f[key]*=100
            # 仅替换能与原生参数唯一对应的描述占位符；未显示的参数仍逐项标注。
            hit=next((i for i,_ in matching if i not in used),None)
            if hit is not None:used.add(hit);model['bindings'].append((hit,n))
    for f in model['fields']:
        f['minimum']=min(f['start'],f['end']);f['maximum']=max(f['start'],f['end'])
    return describe_model(model)


def describe_model(model):
    fields=model['fields'];parts=[]
    for f in fields:
        limits=f"{number(f['minimum'])}～{number(f['maximum'])}{f['unit']}"
        if f['minimum']==f['maximum']:limits=f"固定 {value_text(f)}"
        parts.append(f"{f['label']}：{limits}")
    model['editable']=any(f['minimum']!=f['maximum'] for f in fields)
    model['input']=', '.join(number(f['value']) for f in fields)
    model['summary']=' / '.join(value_text(f) for f in fields) if fields else '固定效果'
    model['rangeText']='\n'.join(parts) if fields else '固定效果，不存在可调整数值范围。'
    if model['nativeText']:
        model['description']=f"{fields[0]['label']}：{value_text(fields[0])}\n已计入当前装备阶数与强化、增幅。"
    elif fields and len(model['bindings'])==len(list(TOKEN.finditer(model['template']))):
        bindings=dict(model['bindings']);idx=iter(range(len(bindings)))
        model['description']=TOKEN.sub(lambda m:value_text(fields[bindings[next(idx)]]),model['template'])
    else:model['description']=re.sub(r'<[^>]+>','',model['nativeDescription'])
    # 当前游戏个别描述本身含非法占位符，不能据此猜测一个层数。
    model['description']='\n'.join('该段游戏说明格式异常，未显示未经确认的效果数值。' if '(#_' in line else line
                                   for line in model['description'].splitlines())
    if not fields:
        numbers=re.findall(r'[-+]?\d+(?:\.\d+)?\s*(?:%|层|次|秒|点|倍)',model['description'])
        if numbers:model['summary']=' / '.join(dict.fromkeys(numbers))+'（固定）'
    return model


def with_values(model,values):
    if len(values)!=len(model['fields']):raise ValueError('实际数值数量不符，请按界面参数顺序填写')
    result=copy.deepcopy(model);rolls=list(model['rolls'])
    for f,value in zip(result['fields'],values):
        if isinstance(value,bool) or not math.isfinite(value):raise ValueError('请输入有限的实际数值')
        lo,hi=f['minimum'],f['maximum']
        if value<lo-TOLERANCE or value>hi+TOLERANCE:
            raise ValueError(f"{f['label']}合法范围为 {number(lo)}～{number(hi)}{f['unit']}")
        # 界面保留四位小数，原值没有被编辑时保留原始 float，避免无意改变词条。
        if abs(value-f['value'])<=TOLERANCE:continue
        value=min(hi,max(lo,value));f['value']=value
        if f['start']!=f['end']:rolls[f['rollIndex']]=min(1,max(0,(value-f['start'])/(f['end']-f['start'])))
    result['rolls']=rolls
    return describe_model(result)


def parse_values(text):
    try:return [float(v.strip().rstrip('%％')) for v in text.replace('，',',').split(',') if v.strip()]
    except ValueError:raise ValueError('请输入实际数值；多个参数用逗号分隔，百分比填写百分数') from None
