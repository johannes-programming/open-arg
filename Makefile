.ONESHELL:
.NOTPARALLEL:
.PHONY: all add amend beautiful beautiful-other beautiful-py beautiful-toml black build canonicalize clean commit commit-version dist echo isort jacobus jacobus-other jacobus-py jacobus-toml logs make-open-arg py311 py312 py313 py314 py315 pypi pyproject-fmt rebase reset ruff ruff-unsafe test test-version toml-sorted upload version
SHELL := /bin/zsh
.SHELLFLAGS := -ec

all: beautiful
	$(MAKE) commit-version;

add:
	git add -A;

amend: add
	git commit --amend --no-edit;

beautiful: beautiful-other beautiful-py beautiful-toml

beautiful-other: jacobus-other
	rm -f setup.cfg
	touch setup.cfg

beautiful-py: jacobus-py ruff

beautiful-toml: canonicalize toml-sorted pyproject-fmt

black: make-open-arg
	conda run -n make-open-arg pip install 'black<26,>=24.5' >/dev/null;
	conda run -n make-open-arg black --line-length=79 . ;

build: beautiful make-open-arg
	conda run -n make-open-arg pip install 'build<2,>=1.3' >/dev/null;
	conda run -n make-open-arg python -m build >/dev/null;

canonicalize: make-open-arg
	conda run -n make-open-arg pip install -e make/canonicalize >/dev/null;
	conda run -n make-open-arg python -m canonicalize -- .;

clean:
	rm -fr 'dist/';
	rm -fr 'logs/';

commit: add
	git commit --allow-empty $(PARAMS);

commit-version: add make-open-arg
	conda run -n make-open-arg pip install 'toml-get<2,>=1.1' >/dev/null;
	git commit --allow-empty "$$(conda run -n make-open-arg python -m toml_get @make/toml-get.txt)";

dist: clean build

echo:
	echo $(PARAMS);

isort: make-open-arg
	conda run -n make-open-arg pip install 'isort<7,>=6.0' >/dev/null;
	conda run -n make-open-arg isort . ;

jacobus: jacobus-other jacobus-py jacobus-toml

jacobus-other: make-open-arg
	conda run -n make-open-arg pip install 'jacobus<3,>=2.5' >/dev/null;
	conda run -n make-open-arg python -m jacobus @make/jacobus-empty.txt;
	cat make/manifest.txt >> MANIFEST.in;
	conda run -n make-open-arg python -m jacobus @make/jacobus-sort.txt;
	conda run -n make-open-arg python -m jacobus @make/jacobus-other-indent.txt;

jacobus-py: make-open-arg
	conda run -n make-open-arg pip install 'jacobus<3,>=2.5' >/dev/null;
	conda run -n make-open-arg python -m jacobus @make/jacobus-py.txt;

jacobus-toml: make-open-arg
	conda run -n make-open-arg pip install 'jacobus<3,>=2.5' >/dev/null;
	conda run -n make-open-arg python -m jacobus @make/jacobus-toml.txt;

logs:
	mkdir -p logs/;

make-open-arg:
	conda run -n base python make/env.py --python=3.11 -- make-open-arg;

py311:
	conda run -n base python make/env.py --python=3.11 -- py311;

py312:
	conda run -n base python make/env.py --python=3.12 -- py312;

py313:
	conda run -n base python make/env.py --python=3.13 -- py313;

py314:
	conda run -n base python make/env.py --python=3.14 -- py314;

py315:
	conda run -n base python make/env.py --python=3.15 -- py315;

pypi: dist
	$(MAKE) upload;

pyproject-fmt: make-open-arg
	conda run -n make-open-arg pip install "pyproject-fmt<3,>=2.30";
	conda run -n make-open-arg pyproject-fmt pyproject.toml >/dev/null 2>/dev/null || conda run -n make-open-arg pyproject-fmt --check pyproject.toml;
	conda run -n make-open-arg pyproject-fmt make/canonicalize/pyproject.toml >/dev/null 2>/dev/null || conda run -n make-open-arg pyproject-fmt --check make/canonicalize/pyproject.toml;

rebase:
	git rebase --empty=drop --interactive $(PARAMS);

reset:
	git reset HEAD~1;

ruff: make-open-arg logs
	conda run -n make-open-arg python -m pip install "ruff<1,>=0.14";
	conda run -n make-open-arg ruff check --fix . >logs/ruff-fix-out.txt 2>logs/ruff-fix-err.txt;
	conda run -n make-open-arg ruff format . >logs/ruff-format-out.txt 2>logs/ruff-format-err.txt;

ruff-unsafe: make-open-arg
	conda run -n make-open-arg ruff check --fix --unsafe-fixes .;

test: IGNORE_FAILURE := || true
test-version: IGNORE_FAILURE :=

test test-version: dist make-open-arg logs
	conda run -n make-open-arg pip install "style-checker<0.3,>=0.2.40";
	conda run -n make-open-arg python -m style_checker -- "**/*.py" > logs/style-out.txt 2> logs/style-err.txt $(IGNORE_FAILURE);
	conda run -n base python make/env.py --python=3.11 --recreate -- mypy-open-arg >/dev/null;
	conda run -n mypy-open-arg pip install dist/*.tar.gz >/dev/null;
	conda run -n mypy-open-arg python run_introspection.py > logs/introspection-out.txt 2> logs/introspection-err.txt $(IGNORE_FAILURE);
	conda run -n mypy-open-arg pip install "mypy<3,>=2.4" >/dev/null;
	conda run -n mypy-open-arg python -m mypy --strict -p open_arg > logs/mypy-pkg-out.txt 2> logs/mypy-pkg-err.txt $(IGNORE_FAILURE);
	conda run -n mypy-open-arg python -m mypy --exclude build --exclude dist --exclude make --strict . > logs/mypy-dir-out.txt 2> logs/mypy-dir-err.txt $(IGNORE_FAILURE);
	conda run -n make-open-arg pip install "mypy<3,>=2.4" >/dev/null;
	conda run -n make-open-arg python -m mypy --strict -- make > logs/mypy-make-out.txt 2> logs/mypy-make-err.txt $(IGNORE_FAILURE);
	conda run -n base python make/env.py --python=3.11 --recreate tests-open-arg >/dev/null;
	conda run -n tests-open-arg pip install dist/*.tar.gz >/dev/null;
	conda run -n tests-open-arg python run_tests.py > logs/tests-out.txt 2> logs/tests-err.txt $(IGNORE_FAILURE);

toml-sorted: make-open-arg
	conda run -n make-open-arg pip install 'toml-sorted<3,>=2.2' >/dev/null;
	conda run -n make-open-arg python -m toml_sorted @make/toml-sorted-all.txt;
	conda run -n make-open-arg python -m toml_sorted @make/toml-sorted-pyproject.txt;

upload: make-open-arg
	conda run -n make-open-arg pip install 'twine<7,>=5.2' >/dev/null;
	conda run -n make-open-arg twine upload 'dist/*';

version:
	$(MAKE) test-version;
	$(MAKE) commit-version;
	$(MAKE) upload;
