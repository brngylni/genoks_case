# Import settings from the settings package
from .settings.base import *

# Import environment-specific settings
import os

environment = os.getenv('DJANGO_ENV', 'development')

if environment == 'production':
    from .settings.production import *
elif environment == 'testing':
    try:
        from .settings.testing import *
    except ImportError:
        pass
else:
    from .settings.development import *