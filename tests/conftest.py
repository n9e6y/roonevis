import os

# The builder may have a real recording as the sample (bench/sample.py). The tests always use the invented one.
os.environ["ROONEVIS_SAMPLE"] = os.devnull + "/none"
