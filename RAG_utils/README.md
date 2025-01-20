# install package for dev
pip install -e RAG_utils/
# build wheel file
pip install setuptools wheel
python3 -m pip install --upgrade build
python3 -m build RAG_utils/
