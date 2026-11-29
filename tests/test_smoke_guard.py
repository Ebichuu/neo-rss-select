import pathlib,subprocess,sys,unittest
class Tests(unittest.TestCase):
 def test_smoke_refuses_non_isolated_invocation_before_neo_imports(self):
  import os
  script=pathlib.Path(__file__).parents[1]/'scripts/neo_smoke.py'
  env={k:v for k,v in os.environ.items() if k!='RSSSELECT_ISOLATED_SMOKE'}
  run=subprocess.run([sys.executable,str(script)],capture_output=True,text=True,env=env)
  self.assertNotEqual(run.returncode,0)
  self.assertIn('RSSSELECT_ISOLATED_SMOKE',run.stderr)
if __name__=='__main__':unittest.main()
