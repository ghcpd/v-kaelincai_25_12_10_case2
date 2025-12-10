import sys, os
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
# Compatibility patch for environments where werkzeug.__version__ is missing
try:
    import werkzeug
    _ = werkzeug.__version__
except Exception:
    try:
        import importlib
        werkzeug = importlib.import_module('werkzeug')
        if not hasattr(werkzeug, '__version__'):
            setattr(werkzeug, '__version__', '2.1.0')
    except Exception:
        pass
