web: python manage.py migrate --settings=config.settings.prod && gunicorn config.wsgi:application --workers 3 --timeout 60
worker: python manage.py trim_broker --settings=config.settings.prod && celery -A config worker -Q research,crawl,parse,triage,extract,resolve,adjudicate,project,analytics,analysis --loglevel=info --concurrency 1 --max-tasks-per-child=100
