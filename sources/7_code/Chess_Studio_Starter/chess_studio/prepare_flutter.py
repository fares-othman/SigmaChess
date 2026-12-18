"""Generate Flutter platform hosts with the installed SDK, then install the app source."""
from pathlib import Path
import plistlib
import shutil
import subprocess
import xml.etree.ElementTree as ET

root = Path(__file__).resolve().parent
dest = root / 'client'
if dest.exists():
    raise SystemExit('client already exists. Use its Flutter project directly.')
tool = shutil.which('flutter')
if not tool:
    raise SystemExit('Install Flutter and add it to PATH first.')
subprocess.run([tool, 'create', '--empty', '--no-pub', '--platforms=android,ios,windows,macos,web',
                '--project-name', 'chess_studio', str(dest)], check=True)
shutil.copytree(root/'app', dest, dirs_exist_ok=True)
uri = 'http://schemas.android.com/apk/res/android'
ET.register_namespace('android',uri)
key = '{' + uri + '}'
manifest = dest / 'android/app/src/main/AndroidManifest.xml'
doc = ET.parse(manifest)
if not any(n.get(key+'name')=='android.permission.INTERNET' for n in doc.findall('uses-permission')):
    ET.SubElement(doc.getroot(),'uses-permission',{key+'name':'android.permission.INTERNET'})
activity = doc.find('application/activity')
ET.SubElement(activity, 'meta-data', {key+'name':'flutter_deeplinking_enabled', key+'value':'false'})
intent = ET.SubElement(activity,'intent-filter')
ET.SubElement(intent,'action',{key+'name':'android.intent.action.VIEW'})
for category in ['DEFAULT','BROWSABLE']:
    ET.SubElement(intent,'category',{key+'name':'android.intent.category.'+category})
ET.SubElement(intent,'data',{key+'scheme':'org.chessstudio.app',key+'host':'login-callback'})
doc.write(manifest, encoding='utf-8',xml_declaration=True)
for platform in ['ios','macos']:
    path = dest/platform/'Runner/Info.plist'
    data=plistlib.loads(path.read_bytes())
    data.setdefault('CFBundleURLTypes',[]).append({'CFBundleURLSchemes':['org.chessstudio.app']})
    if platform=='ios':
        data['FlutterDeepLinkingEnabled']=False
    path.write_bytes(plistlib.dumps(data))
for path in (dest/'macos/Runner').glob('*.entitlements'):
    data=plistlib.loads(path.read_bytes())
    data['com.apple.security.network.client']=True
    path.write_bytes(plistlib.dumps(data))
subprocess.run([tool,'pub','get'],cwd=dest,check=True)
print('Open client/ to run Flutter.')
