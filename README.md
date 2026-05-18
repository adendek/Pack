# Pack 

The social network app for dogs and dog owners. 

![main_view.png](docs%2Fimgs%2Fmain_view.png)

## Documentation

The project documentation is available [here](https://adendek.github.io/pack/).

The documentation contribution guide is hosted [here](/docs/README.md).

## Quick Start

### Prerequisites

- **Python 3.12+**
- **UV package manager** (recommended) or pip

### Quick Installation

```bash
# Clone the repository
git clone <repository-url>
cd nogu

# Install UV (if not already installed)
curl -LsSf https://astral.sh/uv/install.sh | sh

# Install dependencies
uv sync
```

## Installation

### Using UV (Recommended)

The project uses [UV](https://github.com/astral-sh/uv) for fast dependency management:

```bash
# Install UV
curl -LsSf https://astral.sh/uv/install.sh | sh

# Install all dependencies (including dev dependencies)
uv sync

# Activate the virtual environment
source .venv/bin/activate  # On Unix/macOS
# or
.venv\Scripts\activate  # On Windows
```

### Using pip

If you prefer using pip:

```bash
# Create a virtual environment
python -m venv venv
source venv/bin/activate  # On Unix/macOS
# or
venv\Scripts\activate  # On Windows

# Install dependencies
pip install -e .
```

### Verify Installation

```bash
# Check Python version (should be 3.10+)
python --version

# Verify key dependencies
python -c " import torch; print('Dependencies OK')"
```

## Local deployment

To deploy the application locally (localhost), you need to clone the repository install all dependencies + stockbot.


Then you need to run the following steps:

1. Make [migrations](https://docs.djangoproject.com/en/4.2/topics/migrations/)
```bash
uv run python pack/manage.py makemigrations 
```
This is optional step. Usually, all migrations are done. However, to be on the safe side, just run it. 

2. Migrate the database. 

```bash
uv run python pack/manage.py migrate 
```
This command translates Models into db tables. 
3. Create superuser 

```bash
uv run python pack/manage.py createsuperuser
```
We need superuser to have access to admin panel - http://127.0.0.1:8000/admin

4. Export initial db entries to database. 

```bash 
uv run python pack/manage.py loaddata base/fixtures/*.yaml 
```

Those entries are saved as fixtures yaml files. 

6. Run server: 

```bash
uv run python pack/manage.py runserver
```

If everything works fine, you should see the following message 

```
(base) gnnvb@Mac-C02FR5J4MD6R pack % uv run python pack/manage.py runserver       
Settings file: pack.settings.dev_local_db
Settings file: pack.settings.dev_local_db
Watching for file changes with StatReloader
Performing system checks...

System check identified no issues (0 silenced).
May 18, 2026 - 15:56:42
Django version 4.2.30, using settings 'pack.settings.dev_local_db'
Starting development server at http://127.0.0.1:8000/
Quit the server with CONTROL-C.

```

and the http://127.0.0.1:8000/ should be reachable. 

