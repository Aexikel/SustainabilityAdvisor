# EcoSort Advisor

Take a photo of your waste, and a YOLOv8 model finds each item and tells you how to dispose of it. Built as a capstone project for SkillsForFuture by EduNet Foundation.

![EcoSort Advisor home screen](docs/screenshot.jpg)

## What it does

- Detects 18 kinds of litter in up to five photos, or a camera shot
- Shows disposal advice and recovery points for each item
- Optional: accounts with a scan history (Supabase)
- Optional: questions about how to avoid or reuse the waste (Gemini)

Scanning needs no account and no API keys.

## The model

YOLOv8s (11.1 million parameters), fine-tuned for 50 epochs at 640 px with [`train.py`](train.py) on an 18-class version of the [TACO](https://github.com/pedropro/TACO) litter dataset. Results on the validation set, read from the training record saved in `best.pt`:

| Metric | Score |
|---|---|
| Precision | 67.6% |
| Recall | 38.6% |
| mAP50 | 42.2% |
| mAP50-95 | 32.0% |

In plain words: when it names an item it is right about two times in three, but it misses more than half of the items.

## A bug worth knowing about

The first version passed photos to YOLO as NumPy arrays. YOLO reads those as blue-green-red, while the photos were red-green-blue, so the model saw every photo with red and blue swapped. No error appeared, but it could change the answer: the same street photo gave "Carton" with the colours swapped and "Cup" without (both wrong, as it happens). I have not measured the effect on accuracy. [`detector.py`](detector.py) now passes the image object itself, and a test checks that a red image stays red.

## Limitations

- It can label things that are not waste. In one street photo it called a road sign a cup.
- Recycling rules differ by area, so check local guidance.
- Points are set by hand for each item type. They are not a measurement of environmental impact.

## Run it locally

Needs Python 3.13, the version it was tested with.

```bash
git clone https://github.com/Aexikel/SustainabilityAdvisor.git
cd SustainabilityAdvisor
python3.13 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

To switch on accounts or Gemini, copy `.streamlit/secrets.example.toml` to `.streamlit/secrets.toml` and fill in the keys. [`docs/schema.sql`](docs/schema.sql) creates the history table with row level security, so people can only read their own scans.

Run the tests:

```bash
pip install pytest
pytest
```

## Project layout

| File | Purpose |
|---|---|
| `app.py` | The Streamlit interface |
| `detector.py` | Opens photos, runs the model, groups the results |
| `advisor.py` | Advice and points for each item |
| `train.py` | Training script |

## Credits

Built by a team of three:

- Nikhil ([@Aexikel](https://github.com/Aexikel)), team lead
- Mohanraj
- Manvanth

The training photos and labels come from TACO:

> Pedro F. Proença and Pedro Simões. *TACO: Trash Annotations in Context for Litter Detection.* [arXiv:2003.06975](https://arxiv.org/abs/2003.06975), 2020.
