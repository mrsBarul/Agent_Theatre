import argparse, json, os, getpass, shutil
from pathlib import Path
from dotenv import load_dotenv
load_dotenv()
import theatre
import media

def main():
    p=argparse.ArgumentParser(description='Последний сигнал: пьеса, аудио и комикс')
    p.add_argument('--reuse-play',action='store_true',help='Использовать существующий outputs/play.json')
    p.add_argument('--preview',action='store_true',help='Сгенерировать только первые 3 медиакадра')
    p.add_argument('--no-images',action='store_true')
    p.add_argument('--no-voice',action='store_true')
    p.add_argument('--consent',action='store_true',help='Подтверждаю согласие владельцев голосов и лицензию XTTS')
    args=p.parse_args()
    if not args.no_voice and not args.consent:
        print('XTTS использует образцы голосов. Условия: https://huggingface.co/coqui/XTTS-v2/blob/main/LICENSE.txt')
        if input('Есть согласие всех владельцев голосов, принимаете лицензию? [yes/no] ').strip().lower()!='yes':
            p.error('Для запуска без синтеза укажите --no-voice.')
    if not args.reuse_play or not args.no_images:
        if not os.getenv('OPENAI_API_KEY'):
            os.environ['OPENAI_API_KEY']=getpass.getpass('Новый OpenAI API key: ')
    if args.reuse_play: play=json.loads((theatre.OUT/'play.json').read_text(encoding='utf-8'))
    else:
        theatre.setup_local(); play=theatre.run_all(); theatre.unload_local()
    images=None if args.no_images else media.OpenAIImages()
    voice=None if args.no_voice else media.LocalVoices(consent=True)
    rows=media.prepare(play,image_maker=images,voice_maker=voice,limit=3 if args.preview else None)
    print(f'Реплик: {len(rows)}, изображений: {sum(bool(r["image"]) for r in rows)}, аудио: {sum(bool(r["audio"]) for r in rows)}')
    print('Откройте:', theatre.OUT/'theatre.html')
if __name__=='__main__': main()
