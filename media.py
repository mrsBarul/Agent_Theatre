"""Один уникальный кадр и одна аудиодорожка на реплику. Повторный запуск пропускает готовые файлы."""
import base64, hashlib, json, os, wave
from pathlib import Path
from contextlib import ExitStack
from html import escape
from PIL import Image

ROOT=Path(__file__).resolve().parent
OUT=ROOT/'outputs'
CAST={'Вера':'vera','Марк':'mark','Эхо':'echo'}
DESIGN=('Vera: woman age 34, straight short dark brown bob, amber utility jacket, black undersuit; '
        'Mark: man age 36, short wavy dark blond hair, short stubble, teal-gray work jacket; '
        'Echo: bodiless station AI, cyan waveform on a rectangular wall monitor, never a humanoid. '
        'Underground research station in 2049, graphite steel consoles, dim turquoise lights, amber practical lights. '
        'Adult cinematic science fiction graphic novel, expressive realistic anatomy, fine ink lines, textured shadows, muted palette.')

def atomic(path,data):
    tmp=path.with_suffix(path.suffix+'.tmp'); tmp.write_bytes(data); tmp.replace(path)

def png_ok(path):
    try:
        with Image.open(path) as im: im.verify(); return im.format=='PNG'
    except (OSError,ValueError): return False

def wav_ok(path):
    try:
        with wave.open(str(path),'rb') as f: return f.getnframes()>0
    except (OSError, EOFError, wave.Error): return False

def panel_prompt(row,previous,stage):
    return (DESIGN+'\nCreate ONE borderless widescreen comic panel, not a collage. Reference image is a character and location guide; do not reproduce the sheet layout. '
            'No letters, captions, speech bubbles, or logos; captions will be rendered separately. Match the exact recurring appearance and clothing. '
            'Show a meaningful distinct camera angle, expression and action for the current line. Only show characters physically in the scene. '
            f'Current scene: {stage}. Previous line: {previous}. Speaker: {row["speaker"]}. '
            f'Current Russian dialogue: {row["line"]}. Stage direction: {row.get("direction", "")}. '
            'If Echo speaks, emphasize the wall display and the human reaction. Maintain logical continuity, do not depict future events.')

class OpenAIImages:
    def __init__(self):
        from openai import OpenAI
        self.client=OpenAI(timeout=240,max_retries=2)
        self.model=os.getenv('IMAGE_MODEL','gpt-image-2.5-flare')
        self.quality=os.getenv('IMAGE_QUALITY','medium')
    def __call__(self,prompt,refs=()):
        kw=dict(model=self.model,prompt=prompt,quality=self.quality,size='1536x1024')
        if refs:
            with ExitStack() as stack:
                files=[stack.enter_context(Path(x).open('rb')) for x in refs]
                result=self.client.images.edit(image=files,**kw)
        else: result=self.client.images.generate(**kw)
        return base64.b64decode(result.data[0].b64_json)

class LocalVoices:
    def __init__(self,consent=False):
        if not consent: raise ValueError('Нужно подтвердить согласие всех владельцев голосов и условия лицензии XTTS.')
        os.environ['COQUI_TOS_AGREED']='1'  # Only after explicit consent above.
        import torch
        from TTS.api import TTS
        self.tts=TTS('tts_models/multilingual/multi-dataset/xtts_v2').to('cuda' if torch.cuda.is_available() else 'cpu')
    def __call__(self,row,path):
        ref=ROOT/'voices'/f'{CAST[row["speaker"]]}.wav'
        self.tts.tts_to_file(text=row['line'],speaker_wav=str(ref),language='ru',file_path=str(path))

def prepare(play, directory=OUT, image_maker=None, voice_maker=None, limit=None):
    directory=Path(directory); directory.mkdir(parents=True,exist_ok=True)
    panels=directory/'panels'; panels.mkdir(exist_ok=True)
    audio=directory/'audio'; audio.mkdir(exist_ok=True)
    rows=play['dialogue'][:limit]
    if not rows: raise ValueError('Нет реплик')
    stages={x['scene']:x['description'] for x in play.get('stage_events',[])}
    ref=directory/'characters.png'
    ref_prompt=DESIGN+' Make a single visual reference sheet: clear views of Vera, Mark, Echo monitor and station interior. No text.'
    if image_maker and not png_ok(ref): atomic(ref,image_maker(ref_prompt))
    manifest=[]
    for i,row in enumerate(rows,1):
        prev=rows[i-2] if i>1 and rows[i-2].get('scene')==row.get('scene') else None
        stage=stages.get(row.get('scene'),'Underground station')
        prompt=panel_prompt(row,prev['line'] if prev else 'Beginning of scene',stage)
        # Content hash prevents stale media when the script, model or voice reference changes.
        voice_ref=ROOT/'voices'/f'{CAST[row["speaker"]]}.wav'
        voice_sig=hashlib.sha256(voice_ref.read_bytes()).hexdigest() if voice_ref.exists() else ''
        im_sig=hashlib.sha256((prompt+os.getenv('IMAGE_MODEL','gpt-image-2.5-flare')+os.getenv('IMAGE_QUALITY','medium')).encode()).hexdigest()[:12]
        au_sig=hashlib.sha256((row['line']+row['speaker']+voice_sig).encode()).hexdigest()[:12]
        img=panels/f'{i:03d}_{im_sig}.png'; wav=audio/f'{i:03d}_{au_sig}.wav'
        print(f'Кадр {i}/{len(rows)} · {row["speaker"]}',flush=True)
        if image_maker and not png_ok(img):
            refs=[ref]
            if prev and manifest[-1]['image']: refs.append(directory/manifest[-1]['image'])
            atomic(img,image_maker(prompt,refs))
            if not png_ok(img): raise ValueError(f'Некорректный PNG: {img}')
        if voice_maker and not wav_ok(wav):
            tmp=wav.with_suffix('.tmp.wav'); voice_maker(row,tmp)
            if not wav_ok(tmp): raise ValueError(f'Некорректный WAV: {tmp}')
            tmp.replace(wav)
        manifest.append(dict(row,id=i,stage=stage,prompt=prompt,image=str(img.relative_to(directory)) if png_ok(img) else None,audio=str(wav.relative_to(directory)) if wav_ok(wav) else None))
        atomic(directory/'manifest.json',json.dumps(manifest,ensure_ascii=False,indent=2).encode())
    render(manifest,directory/'theatre.html',total=len(play['dialogue']))
    return manifest

def render(rows,path,total=None):
    data=json.dumps(rows,ensure_ascii=False).replace('<','\\u003c')
    template=(ROOT/'player.html').read_text(encoding='utf-8')
    atomic(path,template.replace('__DATA__',data).replace('__TOTAL__',str(total or len(rows))).encode())
