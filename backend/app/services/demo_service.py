"""Built-in demo dataset.

Generates two clearly labelled SYNTHETIC papers as real PDFs (with PyMuPDF)
and ingests them through the normal pipeline. Every page carries the banner
"DEMO DATASET — SYNTHETIC" and the front matter states that the paper is not
real research. They exist only to demonstrate the system when no real paper
is at hand.
"""

from __future__ import annotations

from pathlib import Path

import pymupdf as fitz

BANNER = "DEMO DATASET — SYNTHETIC · Not a real research paper · Generated for ResearchPilot AI demonstrations"
DISCLAIMER = (
    "Disclaimer: this is a synthetic demonstration document created for the ResearchPilot AI demo. "
    "The methods, datasets and numbers below are fictional and must not be cited as research findings."
)

PAPERS = {
    "synthetic_demo_paper_a.pdf": {
        "title": "Lexicon-Augmented BiLSTM Networks for Sentiment Classification of Product Reviews",
        "authors": "Demo Author A, Demo Author B (fictional)",
        "sections": [
            ("Abstract", [
                "Sentiment classification of short product reviews remains difficult when reviews contain domain-specific "
                "slang, negation and sarcasm. In this synthetic study we address the problem that purely data-driven "
                "classifiers misinterpret negated sentiment words. We propose a lexicon-augmented bidirectional LSTM "
                "(LA-BiLSTM) that combines word embeddings with features from a sentiment lexicon. On the fictional "
                "ShopReviews-50K dataset the model reaches an accuracy of 89.2% and a macro F1 score of 0.874.",
            ]),
            ("1 Introduction", [
                "Online retailers receive thousands of product reviews every day, and automatic sentiment classification "
                "helps summarise customer opinion. The research problem we study is that neural classifiers often fail on "
                "negation, for example in the sentence 'not bad at all'. Our goal is to inject prior lexical knowledge into "
                "a neural network so that negated sentiment is handled correctly without large amounts of extra labelled data.",
                "Our contributions are threefold: a lexicon feature layer, a negation-scope detector, and an evaluation on "
                "a review dataset with an analysis of errors.",
            ]),
            ("2 Methodology", [
                "Our method encodes each review with 300-dimensional GloVe word embeddings followed by a two-layer "
                "bidirectional LSTM with 256 hidden units per direction. In parallel, every token is looked up in a "
                "sentiment lexicon, producing a polarity score between -1 and 1.",
                "A rule-based negation-scope detector flips the lexicon polarity of tokens that follow a negation cue such "
                "as 'not', 'never' or 'no' until the next punctuation mark. The BiLSTM hidden states and the lexicon "
                "features are concatenated and passed through an attention pooling layer and a softmax classifier.",
                "The model is trained with cross-entropy loss using the Adam optimizer with a learning rate of 0.001, a "
                "batch size of 64 and dropout of 0.3 for 10 epochs.",
            ]),
            ("3 Dataset", [
                "We use the fictional ShopReviews-50K dataset, which contains 50,000 English product reviews labelled as "
                "positive, negative or neutral. The dataset is split into 40,000 training, 5,000 validation and 5,000 test "
                "reviews. Reviews have an average length of 42 tokens. All reviews are in English.",
            ]),
            ("4 Evaluation", [
                "We evaluate the model using accuracy and macro-averaged F1 score on the held-out test set. We compare "
                "against a logistic regression baseline with TF-IDF features and a plain BiLSTM without lexicon features. "
                "Each configuration is trained with three random seeds and we report the mean.",
            ]),
            ("5 Results", [
                "The LA-BiLSTM achieves 89.2% accuracy and a macro F1 of 0.874, compared with 84.1% accuracy for the "
                "TF-IDF logistic regression baseline and 87.0% for the plain BiLSTM. The largest gains are observed on "
                "reviews that contain negation, where the error rate drops by 31% relative to the plain BiLSTM.",
                "Our key finding is that explicit lexicon features with negation handling improve robustness on negated "
                "sentiment while adding only 2% to the training time.",
            ]),
            ("6 Limitations", [
                "Our study has several limitations. First, the model was evaluated only on English reviews from a single "
                "domain, so its behaviour on other languages or domains is unknown. Second, the negation detector is "
                "rule-based and cannot handle sarcasm or implicit negation. Third, the sentiment lexicon must be manually "
                "curated, which limits scalability to new domains.",
            ]),
            ("7 Conclusion", [
                "We presented LA-BiLSTM, a lexicon-augmented recurrent model for review sentiment classification. "
                "Future work will explore learned negation scope and evaluation on additional domains.",
            ]),
        ],
    },
    "synthetic_demo_paper_b.pdf": {
        "title": "Fine-Tuning Compact Transformers for Efficient Sentiment Analysis of Movie Reviews",
        "authors": "Demo Author C, Demo Author D (fictional)",
        "sections": [
            ("Abstract", [
                "Large pre-trained transformers achieve strong results on sentiment analysis but are expensive to deploy. "
                "This synthetic study addresses the problem of deploying accurate sentiment models on low-resource "
                "hardware. We fine-tune a compact 6-layer transformer distilled from a larger teacher model and apply "
                "8-bit quantisation. On the fictional MovieTalk-20K dataset the compact model reaches an F1 score of 0.902 "
                "while running 3.4 times faster than its teacher.",
            ]),
            ("1 Introduction", [
                "Sentiment analysis of movie reviews is widely used to summarise audience reception. The problem we "
                "address is that state-of-the-art transformer models are too slow and memory-hungry for on-device use. "
                "Our objective is to retain most of the accuracy of a large model while reducing latency and memory.",
            ]),
            ("2 Approach", [
                "Our approach uses knowledge distillation: a 6-layer student transformer with a hidden size of 384 is "
                "trained to match the soft predictions of a 12-layer teacher transformer. The student is then fine-tuned on "
                "labelled movie reviews with a classification head on the first token.",
                "After fine-tuning we apply post-training 8-bit dynamic quantisation to the linear layers. Training uses the "
                "AdamW optimizer with a learning rate of 3e-5, a batch size of 32, linear warm-up over 10% of steps and 4 epochs.",
            ]),
            ("3 Data", [
                "Experiments use the fictional MovieTalk-20K dataset of 20,000 English movie reviews with binary "
                "positive/negative labels, split into 16,000 training and 4,000 test reviews. Reviews are longer than "
                "product reviews, with an average length of 230 tokens, and were truncated to 256 tokens.",
            ]),
            ("4 Experimental Evaluation", [
                "We report binary F1 score, accuracy and inference latency in milliseconds per review measured on a "
                "4-core laptop CPU. Baselines are the 12-layer teacher model and a fastText classifier.",
            ]),
            ("5 Results", [
                "The compact student reaches an F1 of 0.902 and 90.5% accuracy, compared with 0.921 F1 for the teacher "
                "and 0.861 for fastText. Median latency is 18 ms per review for the quantised student versus 61 ms for the "
                "teacher. Our main finding is that distillation plus quantisation keeps 98% of the teacher's F1 while "
                "running 3.4 times faster.",
            ]),
            ("6 Limitations", [
                "This work has limitations. The evaluation covers only binary sentiment, not neutral or fine-grained labels. "
                "Latency was measured on a single hardware configuration. Truncating reviews to 256 tokens may discard "
                "sentiment expressed at the end of long reviews.",
            ]),
            ("7 Conclusion", [
                "Compact distilled transformers are a practical option for efficient sentiment analysis. Future work will "
                "study multi-class sentiment and other hardware platforms.",
            ]),
        ],
    },
}

MARGIN = 64
PAGE_W, PAGE_H = 595, 842
BODY_SIZE = 10.5
HEADING_SIZE = 13


def _new_page(pdf: fitz.Document) -> tuple[fitz.Page, float]:
    page = pdf.new_page(width=PAGE_W, height=PAGE_H)
    page.draw_rect(fitz.Rect(0, 0, PAGE_W, 30), color=None, fill=(0.98, 0.93, 0.80))
    page.insert_textbox(fitz.Rect(MARGIN, 9, PAGE_W - MARGIN, 26), BANNER, fontsize=8, fontname="hebo", color=(0.55, 0.30, 0.0), align=1)
    return page, 56


def _write(pdf: fitz.Document, page: fitz.Page, y: float, text: str, size: float, font: str) -> tuple[fitz.Page, float]:
    for _ in range(2):
        rect = fitz.Rect(MARGIN, y, PAGE_W - MARGIN, PAGE_H - MARGIN)
        shape = page.new_shape()
        remaining = shape.insert_textbox(rect, text, fontsize=size, fontname=font, lineheight=1.35)
        if remaining >= 0:
            shape.commit()
            return page, y + (rect.height - remaining) + size * 0.9
        page, y = _new_page(pdf)  # did not fit - start a new page
    raise RuntimeError("Paragraph too long for one page")


def build_demo_pdf(path: Path, spec: dict) -> None:
    pdf = fitz.open()
    pdf.set_metadata({"title": f"[SYNTHETIC DEMO] {spec['title']}", "author": spec["authors"], "subject": "Synthetic demo document"})
    page, y = _new_page(pdf)
    page, y = _write(pdf, page, y + 6, spec["title"], 17, "hebo")
    page, y = _write(pdf, page, y, spec["authors"], 10, "helv")
    page, y = _write(pdf, page, y, DISCLAIMER, 9, "heit")
    for i, (heading, paragraphs) in enumerate(spec["sections"]):
        if i in (3, 6):  # spread the content over several pages so citations show distinct page numbers
            page, y = _new_page(pdf)
        page, y = _write(pdf, page, y + 4, heading, HEADING_SIZE, "hebo")
        for para in paragraphs:
            page, y = _write(pdf, page, y, para, BODY_SIZE, "helv")
    path.parent.mkdir(parents=True, exist_ok=True)
    pdf.save(path)
    pdf.close()


def build_demo_files(directory: Path) -> list[Path]:
    paths = []
    for filename, spec in PAPERS.items():
        path = directory / filename
        build_demo_pdf(path, spec)
        paths.append(path)
    return paths
