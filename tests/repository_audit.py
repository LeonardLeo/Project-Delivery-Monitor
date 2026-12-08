"""Check published screenshot integrity and local documentation links."""
import hashlib,json,re,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def main():
    tracked=subprocess.check_output(['git','ls-files'],cwd=ROOT,text=True).splitlines()
    docs=['README.md','docs/verification.md','docs/screenshots/README.md']
    missing=[]
    for name in docs:
        p=ROOT/name
        for target in re.findall(r'\]\(([^)]+)\)',p.read_text()):
            if re.match(r'^(?:https?://|#|mailto:)',target):continue
            if not (p.parent/target.split('#')[0]).exists():missing.append((name,target))
    assert not missing,missing
    manifest=json.loads((ROOT/'docs/screenshots/manifest.json').read_text())
    for entry in manifest['images']:
        p=ROOT/'docs/screenshots'/entry['file']
        raw=p.read_bytes()
        assert raw[:8]==b'\x89PNG\r\n\x1a\n'
        assert hashlib.sha256(raw).hexdigest()==entry['sha256']
    obsolete=[n for n in tracked if n.startswith('demo/') and (n.endswith('.png') or n=='demo/index.html')]
    assert not obsolete,obsolete
    assert not any(n.startswith(('raw/','artifacts/')) or n.endswith('.sqlite') for n in tracked)
    print(json.dumps({'local_links':'passed','screenshots_verified':len(manifest['images']),'obsolete_generated_demo_files':len(obsolete),'tracked_files':len(tracked)}))
if __name__=='__main__':main()
