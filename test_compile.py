import urllib.request as u
import json
import sys

code = '''#include <iostream>
using namespace std;
int main(){ 
    int a, b;
    cin >> a >> b;
    cout << "Suma: " << a + b << endl; 
    return 0; 
}'''

stdin = "3 5"

data = json.dumps({
    'code': code, 
    'language': 'cpp',
    'stdin': stdin
}).encode('utf-8')

req = u.Request(
    'http://127.0.0.1:8000/compile',  # PORT 8000
    data=data, 
    headers={'Content-Type': 'application/json'}
)

try:
    with u.urlopen(req, timeout=20) as resp:
        body = resp.read().decode('utf-8')
        print('✅ STATUS:', resp.status)
        result = json.loads(body)
        if result.get('output'):
            print('📤 Output:')
            print(result['output'])
        if result.get('error'):
            print('❌ Eroare:')
            print(result['error'])
        if result.get('exit_code') is not None:
            print(f'🔢 Exit code: {result["exit_code"]}')
except Exception as e:
    print('❌ ERROR:', e)
    sys.exit(1)