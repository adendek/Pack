FROM python:3.12-slim
# this is wrong, needs to be updated soon.
# I'll create issue for that.
# Install slimmed down sentence-transformers
RUN pip install --no-cache-dir --upgrade pip

RUN pip install -r /requirements.txt

COPY . .

# Collect static files
ENV SECRET_KEY "non-secret-key-for-building-purposes"
RUN python manage.py collectstatic --noinput

EXPOSE 8000

CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]
