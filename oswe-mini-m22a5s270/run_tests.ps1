# PowerShell script to run tests on Windows
pytest -q oswe-mini-m22a5s270/tests --junitxml=results/results_post.xml
python oswe-mini-m22a5s270/scripts/parse_junit.py results/results_post.xml results/results_post.json
Get-Content results\results_post.json
