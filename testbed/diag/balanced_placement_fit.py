"""Run the preceding frozen model procedure on the balanced banks."""
from testbed.diag import balanced_placement_study as study
from testbed.diag import mover_history_fit as fit

class Adapter:
 OUT=study.OUT
 read=staticmethod(study.read)
 save=staticmethod(study.save)
 @staticmethod
 def verify():
  reg=study.verify()
  return {'windows':[item['window'] for item in reg['states']]}

if __name__=='__main__':
 fit.study=Adapter
 fit.OUT=study.OUT
 fit.main()
