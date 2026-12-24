import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'src'))
from operyn.assistant.docs import make_markdown_doc, make_csv_table
assert '# Title' in make_markdown_doc('Title',[('S','B')])
assert 'a,b' in make_csv_table(['a','b'],[['1','2']])
print('P091_OK')
