import os

base = r'c:\Users\Administrator\Desktop\dms\dms\web\src\views\gallery'
files_to_check = [
    'manage/components/ProductCrud.vue',
    'manage/components/VersionCrud.vue',
    'manage/components/ViewTypeCrud.vue',
    'manage/components/BindingCrud.vue',
    'product/index.vue',
    'version/index.vue',
    'viewType/index.vue',
    'product/api.ts',
    'viewType/api.ts',
]

output_path = r'c:\Users\Administrator\Desktop\dms\dms\web\src\views\gallery\check_result.md'
results = []

for rel in files_to_check:
    full = os.path.join(base, rel)
    with open(full, 'rb') as f:
        data = f.read()
    is_encrypted = data.startswith(b'\xeb')  # diskpro header starts with 0xEB
    first_line = ''
    if not is_encrypted:
        try:
            text = data.decode('utf-8')
            first_line = text.split('\n')[0][:80]
        except:
            first_line = '(cannot decode)'
    else:
        first_line = '(ENCRYPTED binary)'
    results.append(
        f'{rel}: size={len(data)}, encrypted={is_encrypted}, first_line={first_line}')

with open(output_path, 'w', encoding='utf-8') as f:
    f.write('\n'.join(results))

print('Result written to check_result.md')
