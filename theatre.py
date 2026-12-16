"""Продолжение предыдущей версии: 6 сцен, индивидуальная редактура и локальный Эхо."""
import os, json, re, time, subprocess, shutil
from pathlib import Path
from collections import Counter
from dotenv import load_dotenv
load_dotenv()
ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'outputs'; OUT.mkdir(exist_ok=True)
ARCHIVE = ROOT / 'archive'; ARCHIVE.mkdir(exist_ok=True)
STATE = OUT / 'checkpoint.json'
BIG = os.getenv('DIRECTOR_MODEL', 'gpt-4.1-mini')
SMALL = os.getenv('ECHO_MODEL', 'qwen2.5:7b-instruct-q4_K_M')
HOST = os.getenv('OLLAMA_URL', 'http://127.0.0.1:11434').rstrip('/')

def api(path, data=None, timeout=600):
    import requests
    r = requests.get(HOST+path, timeout=timeout) if data is None else requests.post(HOST+path,json=data,timeout=timeout)
    r.raise_for_status()
    return r.json()

def setup_local():
    try: api('/api/version', timeout=3)
    except Exception as e: raise RuntimeError('Запустите Ollama (ollama serve); в Colab выполните ячейку подготовки.') from e
    installed={x['name'] for x in api('/api/tags')['models']}
    if SMALL not in installed:
        print('Загрузка локальной модели:', SMALL, flush=True)
        api('/api/pull', {'model':SMALL,'stream':False}, timeout=1800)

def use_model(name):
    if name == BIG:
        return

def unload_local():
    api('/api/generate', {'model':SMALL,'keep_alive':0})

def llm(model,system,prompt,schema=None,temperature=0.55,tokens=1200):
    if model == SMALL:
        body={'model':model,'messages':[{'role':'system','content':system},{'role':'user','content':prompt}], 'stream':False,'keep_alive':'10m','options':{'temperature':temperature,'num_ctx':8192,'num_predict':tokens}}
        if schema is not None: body['format']=schema
        text=api('/api/chat',body,timeout=900)['message']['content']
    else:
        from openai import OpenAI
        kwargs={'model':model,'messages':[{'role':'system','content':system},{'role':'user','content':prompt}], 'temperature':temperature,'max_completion_tokens':max(tokens,2500)}
        if schema is not None:
            kwargs['response_format']={'type':'json_object'}
            kwargs['messages'][0]['content'] += '\nВерни JSON строго по схеме: '+json.dumps(schema,ensure_ascii=False)
        text=OpenAI(timeout=120,max_retries=2).chat.completions.create(**kwargs).choices[0].message.content
    if not text or not text.strip(): raise ValueError('Пустой ответ модели')
    return re.sub(r'<think>.*?</think>','',text,flags=re.S).strip()

# 4. Архив станции и инструмент поиска (вымышленные документы пьесы)
DOCS = {'02_protocol.txt': 'Протокол 7-Б. При росте давления выше 2,4 МПа герметизация отсека обязательна. Дистанционный канал считывания остаётся доступным после герметизации, если переключить питание на резервный контур.\n', '04_power.txt': 'Схема питания. Резервный контур позволяет вести дистанционное наблюдение 18 минут. Переключение занимает 40 секунд. Для этого необходимо отключить буровую установку.\n', '03_history.txt': 'Архив экспедиции 2042. Аналогичная последовательность зарегистрирована до строительства станции. В отчёте предполагался естественный резонанс пород, но источник сигнала так и не установлен.\n', '01_observation.txt': 'Журнал наблюдений, 2049-04-17. Импульс повторяется каждые 47 секунд. После остановки буровой установки период не изменился. На резервном датчике сигнал слабее, но сохраняется.\n'}
for name, text in DOCS.items(): (ARCHIVE/name).write_text(text,encoding='utf-8')

def words(text): return set(re.findall(r'[а-яё0-9]{3,}',text.lower()))
def search_archive(query,k=3):
    q=words(query)
    scored=[]
    for name in sorted(DOCS):
        text=(ARCHIVE/name).read_text(encoding='utf-8')
        # Сопоставляем начала слов, чтобы учитывать русские окончания.
        score=sum(any(a[:5]==b[:5] for b in words(text)) for a in q)
        if score: scored.append({'file':name,'text':text,'score':score})
    return sorted(scored,key=lambda x:-x['score'])[:k]

# 5. Драматургический каркас: шесть сцен, без готовых реплик
NAMES=['Вера','Марк','Эхо']
ROLES={
 'Вера':'Инженер. Уверенная, практичная, сдержанная. Женщина. Давно работает с Марком, ценит его, но не хочет снова потерять коллегу. Об этой потере рассказывает только в третьей сцене второго действия (сцена 4).',
 'Марк':'Геофизик. Мужчина. Увлечён аномалией, но способен признать ошибку. Ему важно, чтобы труд не пропал зря. Не философствует, задаёт конкретные вопросы.',
 'Эхо':'Компьютерный голос станции. Нет тела. Отвечает по существу, без рассуждений о чувствах, иногда с сухой иронией. Не совершает физических действий.'}
STYLE='Современная разговорная русская речь. Реплики короткие, разного ритма. Юмор уместен только как реакция человека, не придумывай забавные метафоры про датчики. Никакого канцелярита, повторения данных, поэтических образов или лекций. Не обращайся к себе. Каждая реплика реагирует на предшествующую. Не добавляй факты, которых нет в контексте. Не цитируй инструкции.'
ACTS=['Сигнал','Архив','Выбор']
SCENES=[
 {'act':1,'title':'После остановки','stage':'На подземной станции 2049 года буровая остановлена. Вера замечает новый импульс на экране.', 'facts':'Импульс повторяется каждые 47 секунд после остановки буровой. На резервном датчике сигнал слабее, но есть. Причина неизвестна.', 'goal':'Вера и Марк проверяют второй датчик. Начинают с бытового разговора, удивляются, исключают поломку одного прибора как достаточное объяснение. Марк просит немного времени. Эхо отвечает на технический вопрос.', 'echo':1},
 {'act':1,'title':'Почему это важно','stage':'Марк изучает график. Вера замечает, что он не собирается уходить.', 'facts':'Марк давно ищет подобную аномалию. Сигнал пока не объяснён. Есть архив старых экспедиций.', 'goal':'Марк объясняет личный интерес, Вера спрашивает, почему он так увлечён. Небольшой спор сменяется договорённостью проверить архив. В конце просят Эхо найти похожие записи; Эхо ещё не сообщает результат.', 'echo':1},
 {'act':2,'title':'Старый отчёт','stage':'Эхо открывает найденный документ. На экране появляется отчёт экспедиции.', 'facts':'Экспедиция 2042 года зарегистрировала аналогичную последовательность до строительства станции. Предполагался естественный резонанс пород, но источник не установлен.', 'goal':'Эхо сообщает конкретную архивную находку. Марк признаёт, что объяснение только через оборудование не годится. Вера не обвиняет его. Они обсуждают, что теперь действительно известно.', 'echo':1,'tool':'history'},
 {'act':2,'title':'Не повторить ошибку','stage':'Марк замечает тревогу Веры. Он прекращает спор и даёт ей договорить.', 'facts':'Вера потеряла коллегу из-за задержки эвакуации. Марк прежде не знал подробностей. Резервный контур даёт 18 минут дистанционного наблюдения; переключение 40 секунд, буровая должна быть отключена. При давлении выше 2,4 МПа герметизация обязательна.', 'goal':'Марк спрашивает, что тревожит Веру. Она простыми словами рассказывает о потере. Он слушает и предлагает найти способ уйти вместе, не потеряв данные. Эхо сообщает возможность резервного питания. Герои решают воспользоваться им.', 'echo':1,'tool':'power'},
 {'act':3,'title':'Сорок секунд','stage':'Вера переключает питание. Марк сохраняет измерения. Через сорок секунд загорается зелёный индикатор.', 'facts':'Переключение успешно завершено. Дистанционный канал доступен, данные передаются и сохранены. До конца резерва остаётся ограниченное время.', 'goal':'Покажи конкретные действия, короткое напряжённое ожидание и подтверждение Эхо, что связь работает. Марк отказывается от идеи остаться и помогает Вере уйти. Без новых аварий.', 'echo':1},
 {'act':3,'title':'По ту сторону двери','stage':'Вера и Марк вышли. Отсек герметизирован. В безопасном помещении на удалённом экране продолжают появляться импульсы.', 'facts':'Оба снаружи, измерения сохранены, дистанционное наблюдение работает. Резерв не бесконечен. Происхождение сигнала остаётся неизвестным.', 'goal':'Эхо подтверждает, что данные поступают. Марк благодарит Веру и признаёт, что она помогла ему найти решение. Вера отвечает тепло, без нравоучений. Заверши историю конкретным результатом и примирением, не вводи новую загадку.', 'echo':1}
]
# 48 реплик. Сценический каркас — авторский; слова и порядок диалога — модели.
assert len(SCENES)==6
# 6. Структурированные ответы, проверка и журнал

def russian(text):
    return isinstance(text,str) and bool(re.search('[а-яё]',text,re.I)) and not any(c.isalpha() and not re.match('[а-яё]',c,re.I) for c in text)

def text_ok(text):
    return russian(text) and 1 <= len(text.split()) <= 65 and bool(re.search(r'[.!?…][»"]?$',text.strip())) and not re.search(r'\b(?:Вера|Марк|Эхо)\s*:',text) and not any(x in text for x in ('<think>','```','[',']'))

def line_ok(speaker,text):
    return text_ok(text) and not re.search(r'\b'+speaker+r'\s*[,!:]',text,re.I)

def obj_schema(props):
    return {'type':'object','properties':props,'required':list(props),'additionalProperties':False}
STR={'type':'string'}
LINE=obj_schema({'speaker':{'type':'string','enum':NAMES},'line':STR,'direction':STR})
SCENE_SCHEMA=obj_schema({'dialogue':{'type':'array','items':LINE,'minItems':8,'maxItems':8}})
REV_SCHEMA=obj_schema({'lines':{'type':'array','items':STR}})

def draft_ok(obj,scene):
    rows=obj.get('dialogue',[])
    if not isinstance(rows,list) or len(rows)!=8: return False
    if not all(isinstance(r,dict) and r.get('speaker') in NAMES and line_ok(r['speaker'],r.get('line','')) and (not r.get('direction') or russian(r['direction'])) for r in rows): return False
    counts=Counter(r['speaker'] for r in rows)
    if counts['Эхо']!=scene['echo'] or min(counts[n] for n in NAMES)<1: return False
    if any(a['speaker']==b['speaker'] for a,b in zip(rows,rows[1:])): return False
    return len({r['line'].casefold() for r in rows})==8

def request_json(model,system,prompt,schema,check,attempts=3):
    last=''
    for i in range(attempts):
        try:
            last=llm(model,system,prompt + ('\nПредыдущий ответ не прошёл формат. Верни только нужный JSON; не обрывай текст.' if i else ''),schema,temperature=0.55 if i==0 else 0.35,tokens=1500)
            obj=json.loads(last)
            if isinstance(obj,dict) and check(obj): return obj
        except (ValueError,TypeError,KeyError) as e: last=str(e)
    raise ValueError('Модель не вернула пригодный результат: '+str(last)[:600])

def fmt(rows): return '\n'.join(f"{r['speaker']}: {r['line']}" for r in rows)
def checkpoint(s):
    tmp=STATE.with_suffix('.tmp'); tmp.write_text(json.dumps(s,ensure_ascii=False,indent=2),encoding='utf-8'); tmp.replace(STATE)


def make_macroplan():
    schema=obj_schema({'beats':{'type':'array','items':STR}})
    prompt='Авторский каркас (не меняй факты и финал):\n'+json.dumps(SCENES,ensure_ascii=False)+'\nСоставь 6 коротких режиссёрских задач, по одной на сцену: эмоциональный переход, конфликт и реакция. Не пиши реплики. JSON beats: массив из 6 строк.'
    return request_json(BIG,'Ты режиссёр научно-фантастической пьесы. Ответ JSON.',prompt,schema,lambda x:isinstance(x.get('beats'),list) and len(x['beats'])==6 and all(isinstance(b,str) and b.strip() for b in x['beats']))['beats']

MACRO_BEATS=[]

def scene_context(i,previous):
    s=SCENES[i]
    return (f"Сцена {i+1}. {s['title']}.\nРежиссёрская задача: {MACRO_BEATS[i] if MACRO_BEATS else s['goal']}\nНа сцене: {s['stage']}\nДостоверно: {s['facts']}\nЗадача: {s['goal']}\n"+
            ('Предыдущий эпизод:\n'+fmt(previous) if previous else 'Начало пьесы.'))


# Фаза A: режиссёр и актёры Вера / Марк (OpenAI)

def make_draft(i, previous):
    scene=SCENES[i]
    system='Ты режиссёр и драматург камерного научно-фантастического театра. '+STYLE
    prompt=scene_context(i,previous)+f"\nНапиши связную сцену ровно из восьми реплик. Все три героя участвуют. Эхо говорит ровно {scene['echo']} раз. Остальные реплики распределены между Верой и Марком. Один герой не говорит два раза подряд. Выбирай очередность самостоятельно, но сохраняй вопрос и ответ рядом. Ремарки короткие и физически возможные; можно оставить пустую строку. Формат: JSON с dialogue, у каждой реплики speaker, line, direction."
    return request_json(BIG,system,prompt,SCENE_SCHEMA,lambda x:draft_ok(x,scene))['dialogue']

def actor_revision(i,rows,speaker):
    indexes=[j for j,r in enumerate(rows) if r['speaker']==speaker]
    system='Ты актёр, работаешь только над своей ролью. '+ROLES[speaker]+' '+STYLE
    prompt=scene_context(i,[])+ '\nЧерновик разговора:\n'+fmt(rows)+f'\nПерепиши только {len(indexes)} реплик персонажа {speaker} в прежнем порядке. Отвечай на соседние слова. Сохрани смысл, факты и логику вопроса-ответа, улучши естественность. Остальных не переписывай. JSON: lines — массив строк.'
    obj=request_json(BIG,system,prompt,REV_SCHEMA,lambda x:isinstance(x.get('lines'),list) and len(x['lines'])==len(indexes) and all(line_ok(speaker,l) for l in x['lines']))
    return dict(zip(indexes,obj['lines']))

def build_phase_a(state):
    use_model(BIG)
    for i,scene in enumerate(SCENES):
        key=str(i)
        if key in state['drafts']: continue
        prev=state['drafts'].get(str(i-1),{}).get('dialogue',[])
        raw=make_draft(i,prev)
        revised=[dict(r) for r in raw]; notes=[]
        for speaker in ('Вера','Марк'):
            try:
                changes=actor_revision(i,raw,speaker)
                for j,line in changes.items(): revised[j]['line']=line
                notes.append({'agent':speaker,'model':BIG,'status':'revised','positions':list(changes)})
            except ValueError as e:
                notes.append({'agent':speaker,'model':BIG,'status':'director_draft_retained','error':str(e)})
        state['drafts'][key]={'original':raw,'dialogue':revised,'actor_calls':notes}
        checkpoint(state)
        print(f'Черновик {i+1}/6: {scene["title"]} готов',flush=True)
# 8. Фаза B: Эхо, собственная модель 7B и поиск по файлам

def echo_tool(i,rows):
    kind=SCENES[i].get('tool')
    if not kind: return None
    options={'history':['экспедиция резонанс пород','последовательность строительство станции'], 'power':['резервный контур переключение','питание дистанционное наблюдение герметизация']}[kind]
    target={'history':'03_history.txt','power':'04_power.txt'}[kind]
    prompt='Выбери поисковый запрос к архиву для ответа на вопрос героев.\n'+fmt(rows)+'\n1. '+options[0]+'\n2. '+options[1]+'\nОтветь цифрой 1 или 2.'
    ans=llm(SMALL,'Ты Эхо, выбираешь запрос к документам.',prompt,tokens=24,temperature=0.1).strip()
    match=re.fullmatch(r'([12])[. ]*',ans); j=int(match.group(1))-1 if match else 0
    queries=[options[j]]; hits=search_archive(queries[0])
    if not any(h['file']==target for h in hits):
        queries.append(options[1-j]); hits+=search_archive(queries[-1])
    found={h['file']:h for h in hits}
    if target not in found: raise RuntimeError('Архивный документ не найден: '+target)
    return {'query':queries[0],'queries':queries,'hits':list(found.values()),'target':target,'selection':'llm' if match else 'default'}

def build_phase_b(state):
    use_model(SMALL)
    for i,scene in enumerate(SCENES):
        key=str(i)
        if key in state['echo']: continue
        rows=state['drafts'][key]['dialogue']; tool=echo_tool(i,rows)
        j=next(j for j,r in enumerate(rows) if r['speaker']=='Эхо')
        docs='\n'.join(h['text'] for h in tool['hits'] if h['file']==tool['target']) if tool else ''
        prompt=scene_context(i,[])+ '\nРазговор до твоей реплики:\n'+fmt(rows[:j])+ '\nЗадача ответа: сообщи только актуальную информацию, не повторяй вопрос и не притворяйся человеком.'
        if docs: prompt+='\nДокумент для ответа:\n'+docs
        if i==5: prompt+='\nПодтверди работу дистанционного канала; не обещай бесконечное питание.'
        obj=request_json(SMALL,ROLES['Эхо']+' '+STYLE,prompt,obj_schema({'line':STR}),lambda x:line_ok('Эхо',x.get('line','')))
        state['echo'][key]={'position':j,'line':obj['line'],'model':SMALL,'tool':tool}
        checkpoint(state); print(f'Эхо {i+1}/6: {obj["line"]}',flush=True)
# Фаза C: редактор согласует сцены (OpenAI), не меняя ответ Эхо

def edit_scene(i,rows,echo,previous):
    scene=SCENES[i]; fixed=echo['position']; rows=[dict(r) for r in rows]; rows[fixed]['line']=echo['line']
    speakers=[r['speaker'] for r in rows]
    system='Ты литературный редактор пьесы. '+STYLE+' Сохраняй роль, адресата и последовательность событий. Если кто-то ошибается, покажи это как предположение, а не факт. Не вводи новые даты, числа и технические измерения.'
    prompt=scene_context(i,previous)+'\nЧерновик после работы актёров:\n'+fmt(rows)+f'\nОтредактируй сцену целиком: ровно 8 реплик, прежний порядок говорящих {speakers}. Реплика Эхо номер {fixed+1} должна остаться дословно: {echo["line"]}\nИсправь реакцию людей на неё. Убери повторы и лишние метафоры, не заставляй всех пересказывать сюжет. Верни dialogue JSON.'
    def valid(o):
        return draft_ok(o,scene) and [r['speaker'] for r in o['dialogue']]==speakers and o['dialogue'][fixed]['line']==echo['line'] and (i!=5 or '?' not in o['dialogue'][-1]['line'])
    try:
        final=request_json(BIG,system,prompt,SCENE_SCHEMA,valid)['dialogue']
        return final,'editor_reviewed',None
    except ValueError as e:
        # Не подставляем авторский текст; оставляем результат моделей и отмечаем необходимость проверки.
        return rows,'merged_draft_needs_review',str(e)

def build_phase_c(state):
    use_model(BIG)
    for i,scene in enumerate(SCENES):
        key=str(i)
        if key in state['final']: continue
        previous=state['final'].get(str(i-1),{}).get('dialogue',[])
        rows,status,error=edit_scene(i,state['drafts'][key]['dialogue'],state['echo'][key],previous)
        state['final'][key]={'dialogue':rows,'status':status,'error':error}
        checkpoint(state)
        print(f'\nДействие {scene["act"]}. {scene["title"]} [{status}]\n{scene["stage"]}\n{fmt(rows)}',flush=True)
# 10. Сохранение результатов, формат совместим с voice_theatre.py и build_theatre.py

def export(state):
    dialogue=[]; trace=[]; stage_events=[]; md=['# Последний сигнал','']
    scenes=[]; plan=[]
    for a,title in enumerate(ACTS,1):
        group=[s for s in SCENES if s['act']==a]
        description=group[0]['stage']
        scenes.append({'act':a,'title':title,'description':description})
        plan.append({'title':title,'scene':description,'goal':' / '.join(s['goal'] for s in group),'source':'authored_story_frame + LLM macroplan','director_beats':state['macroplan'][(a-1)*2:a*2]})
    for i,scene in enumerate(SCENES):
        key=str(i); a=scene['act']; final=state['final'][key]; echo=state['echo'][key]; draft=state['drafts'][key]
        if i%2==0: md += [f'## Действие {a}. {ACTS[a-1]}','']
        md += [f'### {scene["title"]}','',f'*{scene["stage"]}*','']
        stage_events.append({'act':a,'scene':i+1,'description':scene['stage'],'source':'authored_stage'})
        for j,row in enumerate(final['dialogue']):
            direction=row.get('direction','').strip()
            if j==0 and i%2: direction=scene['stage']+(' '+direction if direction else '')
            entry={'act':a,'scene':i+1,'speaker':row['speaker'],'line':row['line'],'direction':direction}
            dialogue.append(entry); md.append(f'**{row["speaker"]}** (*{direction}*): {row["line"]}'); md.append('')
            trace.append({'act':a,'scene':i+1,'turn':j+1,'speaker':row['speaker'],'model':SMALL if row['speaker']=='Эхо' else BIG,'line_source':'echo_agent' if row['speaker']=='Эхо' else final['status'],'tool':echo['tool'] if row['speaker']=='Эхо' else None,'director_draft':draft['original'][j]['line'],'actor_revision':draft['dialogue'][j]['line'],'final_line':row['line']})
    play={'plan':plan,'scenes':scenes,'dialogue':dialogue,'trace':trace,'stage_events':stage_events,'complete':True,'models':{'director':BIG,'Вера':BIG,'Марк':BIG,'Эхо':SMALL},'editorial_method':'LLM editor; Echo line preserved; authored scene frame','review_needed':[int(k)+1 for k,v in state['final'].items() if v['status']!='editor_reviewed']}
    assert len(dialogue)==48 and len(trace)==48
    assert all(len([r for r in dialogue if r['act']==a])==16 for a in (1,2,3))
    for name,obj in [('play.json',play),('trace.json',trace),('generation_log.json',state)]: (OUT/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf-8')
    (OUT/'play.md').write_text('\n'.join(md),encoding='utf-8')
    return play

def run_all():
    global MACRO_BEATS
    state=json.loads(STATE.read_text(encoding='utf-8')) if STATE.exists() else {'drafts':{},'echo':{},'final':{}}
    config={'cloud':BIG,'local':SMALL,'version':2}
    if state.get('config',config)!=config: raise ValueError('Checkpoint создан с другими моделями. Сохраните outputs и начните заново.')
    state['config']=config
    if 'macroplan' not in state:
        state['macroplan']=make_macroplan()
    MACRO_BEATS=state['macroplan']
    checkpoint(state)
    if len(state['drafts'])<6: build_phase_a(state)
    if len(state['echo'])<6: build_phase_b(state)
    if len(state['final'])<6: build_phase_c(state)
    result=export(state)
    print('\nСПЕКТАКЛЬ ГОТОВ:',len(result['dialogue']),'реплик; 3 действия.')
    print('Реплики по героям:',dict(Counter(r['speaker'] for r in result['dialogue'])))
    print('Обращения к архиву:',sum(bool(t['tool']) for t in result['trace']))
    print('Сцены, требующие дополнительной проверки:',result['review_needed'])
    return result