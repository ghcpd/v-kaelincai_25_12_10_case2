import os
p = r'c:\BugBash\workSpace1\oswe-mini-m22a5s270\logs\test_full_output.txt'
if os.path.exists(p):
    os.remove(p)
    print('removed', p)
else:
    print('not found', p)
