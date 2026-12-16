import io, json, wave
from pathlib import Path
from PIL import Image
import pytest
import theatre as t
import media as m


def test_original_structure():
    assert len(t.SCENES)==6
    assert [s['act'] for s in t.SCENES]==[1,1,2,2,3,3]
    assert 'герметизирован' in t.SCENES[-1]['stage']

def test_file_search():
    assert t.search_archive('экспедиция резонанс')[0]['file']=='03_history.txt'
    assert any(h['file']=='04_power.txt' for h in t.search_archive('резервный контур переключение'))
    assert t.search_archive('абракадабра')==[]

def test_validate_dialogue():
    assert t.line_ok('Марк','Вер, дай посмотреть.')
    assert not t.line_ok('Марк','Марк, это я.')
    assert not t.line_ok('Эхо','Незаконченный текст')


def mock_scene(i):
    names=['Вера','Марк','Вера','Марк','Эхо','Вера','Марк','Вера']
    return [{'speaker':s,'line':f'Тестовая реплика {i} номер {j}.','direction':'Тестовая ремарка.'} for j,s in enumerate(names)]


def test_orchestration_and_resume(monkeypatch,tmp_path):
    monkeypatch.setattr(t,'OUT',tmp_path); monkeypatch.setattr(t,'STATE',tmp_path/'checkpoint.json')
    monkeypatch.setattr(t,'make_macroplan',lambda: ['Тестовая задача.']*6)
    monkeypatch.setattr(t,'make_draft',lambda i,prev:mock_scene(i))
    monkeypatch.setattr(t,'actor_revision',lambda i,rows,speaker:{j:r['line'] for j,r in enumerate(rows) if r['speaker']==speaker})
    def fake_json(model,system,prompt,schema,check,attempts=3):
        x={'line':'Тестовый ответ локальной модели.'}; assert check(x); return x
    monkeypatch.setattr(t,'request_json',fake_json)
    monkeypatch.setattr(t,'echo_tool',lambda i,rows: {'target':'test','hits':[{'file':'test','text':'Тест.'}]} if i in (2,3) else None)
    def fake_edit(i,rows,echo,prev):
        rows=[dict(r) for r in rows]; rows[echo['position']]['line']=echo['line']; return rows,'editor_reviewed',None
    monkeypatch.setattr(t,'edit_scene',fake_edit)
    result=t.run_all(); assert result['complete'] and len(result['dialogue'])==48
    assert sum(r['speaker']=='Эхо' for r in result['dialogue'])==6
    assert sum(bool(r['tool']) for r in result['trace'])==2
    assert all(r['final_line']=='Тестовый ответ локальной модели.' for r in result['trace'] if r['speaker']=='Эхо')
    monkeypatch.setattr(t,'make_draft',lambda *args:pytest.fail('Checkpoint не использован'))
    assert t.run_all()==result


def play():
    return {'dialogue':[dict(r,act=1,scene=1) for r in mock_scene(0)[:3]],'stage_events':[{'scene':1,'description':'Тестовая станция'}]}

def fake_image(prompt,refs=()):
    b=io.BytesIO(); Image.new('RGB',(16,16)).save(b,format='PNG'); return b.getvalue()

def fake_voice(row,path):
    with wave.open(str(path),'wb') as f:
        f.setnchannels(1); f.setsampwidth(2); f.setframerate(24000); f.writeframes(b'\x00\x00'*240)


def test_media_mapping_and_cache(tmp_path):
    calls=[]
    def img(prompt,refs=()): calls.append(len(refs)); return fake_image(prompt,refs)
    rows=m.prepare(play(),tmp_path,img,fake_voice)
    assert calls==[0,1,2,2]
    assert len({r['image'] for r in rows})==3 and len({r['audio'] for r in rows})==3
    assert all((tmp_path/r['image']).is_file() and (tmp_path/r['audio']).is_file() for r in rows)
    assert json.loads((tmp_path/'manifest.json').read_text())==rows
    calls.clear()
    m.prepare(play(),tmp_path,img,lambda *a:pytest.fail('Audio cache miss'))
    assert not calls
    html=(tmp_path/'theatre.html').read_text(); assert '__DATA__' not in html and 'Тестовая реплика' in html


def test_media_preview_and_missing(tmp_path):
    rows=m.prepare(play(),tmp_path,limit=1)
    assert len(rows)==1 and rows[0]['image'] is None and rows[0]['audio'] is None
    assert 'Кадр пока не сгенерирован' in (tmp_path/'theatre.html').read_text()


def test_changed_line_invalidates_media(tmp_path):
    a=m.prepare(play(),tmp_path,fake_image,fake_voice)
    p=play();p['dialogue'][0]['line']='Новая тестовая реплика.'
    b=m.prepare(p,tmp_path,fake_image,fake_voice)
    assert a[0]['image']!=b[0]['image'] and a[0]['audio']!=b[0]['audio']
    assert a[1]['image']!=b[1]['image'] # Previous line is part of the visual prompt.


def test_voice_consent():
    with pytest.raises(ValueError): m.LocalVoices(consent=False)


def test_reference_samples():
    for name in m.CAST.values():
        with wave.open(str(m.ROOT/'voices'/f'{name}.wav'),'rb') as f:
            assert f.getnchannels()==1 and f.getframerate()==24000 and f.getnframes()>24000*10
