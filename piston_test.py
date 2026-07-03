import requests
import json

payload = {
    "language": "cpp",
    "version": "10.2.0",
    "files": [
        {
            "name": "main.cpp",
            "content": '#include <iostream>\nusing namespace std;\nint main(){ cout<<"Hello"<<endl; return 0; }'
        }
    ],
    "stdin": ""
}

# URL-ul corect pentru Piston API
url = "https://emkc.org/api/v2/piston/execute"

try:
    r = requests.post(url, json=payload, timeout=15)
    print('STATUS:', r.status_code)
    
    if r.status_code == 200:
        data = r.json()
        print(json.dumps(data, indent=2, ensure_ascii=False))
        
        # Extrage output-ul
        if data.get('run'):
            print('\n📤 Output:')
            print(data['run'].get('output', ''))
            if data['run'].get('stderr'):
                print('\n❌ Eroare:')
                print(data['run']['stderr'])
    else:
        print('RAW:', r.text)
        
except requests.exceptions.Timeout:
    print('❌ Timeout - serverul nu răspunde')
except requests.exceptions.ConnectionError:
    print('❌ Eroare de conexiune')
except Exception as e:
    print('❌ Eroare:', e)