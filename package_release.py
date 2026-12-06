from pathlib import Path
from io import BytesIO
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parent
SKILL = ['studio-wrapped/SKILL.md', 'studio-wrapped/assets/Barlow-Condensed-OFL.txt', 'studio-wrapped/assets/Barlow-OFL.txt', 'studio-wrapped/assets/benchmark-calendar.json', 'studio-wrapped/assets/body.ttf', 'studio-wrapped/assets/display.ttf', 'studio-wrapped/assets/player.html', 'studio-wrapped/assets/pulse.m4a', 'studio-wrapped/requirements.txt', 'studio-wrapped/scripts/build.py', 'studio-wrapped/scripts/inputs.py', 'studio-wrapped/scripts/render.py', 'studio-wrapped/scripts/story.py', 'studio-wrapped/scripts/tracker.py', 'studio-wrapped/studio-profile.example.json']
EXTENSION = ['studio-tracker-export/archive.js', 'studio-tracker-export/benchmark-calendar.json', 'studio-tracker-export/history.js', 'studio-tracker-export/launch.js', 'studio-tracker-export/manifest.json', 'studio-tracker-export/native.js', 'studio-tracker-export/reports.html', 'studio-tracker-export/reports.js']

def archive(entries):
    result = BytesIO()
    with ZipFile(result, 'w', ZIP_DEFLATED) as out:
        for name, data in entries.items():
            out.writestr(name, data)
    return result.getvalue()

def main():
    license_path = ROOT / 'LICENSE'
    if not license_path.is_file() or not license_path.read_text().strip():
        raise SystemExit('Add the approved project license to LICENSE before creating release assets.')
    calendar = 'benchmark-calendar.json'
    if (ROOT/'studio-wrapped/assets'/calendar).read_bytes() != (ROOT/'studio-tracker-export'/calendar).read_bytes():
        raise SystemExit('The shared calendars differ.')
    notices = {'LICENSE':license_path.read_bytes(), 'THIRD-PARTY-NOTICES.md':(ROOT/'THIRD-PARTY-NOTICES.md').read_bytes()}
    skill = {name:(ROOT/name).read_bytes() for name in SKILL}
    skill.update({'studio-wrapped/'+name:data for name,data in notices.items()})
    skill_zip = archive(skill)
    kit = {name:(ROOT/name).read_bytes() for name in EXTENSION}
    kit.update(notices)
    kit['START-HERE.md'] = (ROOT/'START-HERE.md').read_bytes()
    kit['studio-wrapped-skill.zip'] = skill_zip
    dest = ROOT/'dist'
    dest.mkdir(exist_ok=True)
    (dest/'studio-wrapped-skill.zip').write_bytes(skill_zip)
    (dest/'studio-wrapped-kit.zip').write_bytes(archive({'studio-wrapped-kit/'+name:data for name,data in kit.items()}))

if __name__ == '__main__':
    main()
