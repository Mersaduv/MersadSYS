from __future__ import annotations

import sys
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from ai.intent_training_data import INTENT_TRAINING_DATA


def main() -> int:
    try:
        from datasets import Dataset
        from setfit import SetFitModel, SetFitTrainer
    except Exception:
        print("SetFit نصب نیست. برای آموزش اختیاری، packages های setfit و datasets را نصب کنید.")
        return 0

    texts: list[str] = []
    labels: list[str] = []
    for label, examples in INTENT_TRAINING_DATA.items():
        for example in examples:
            texts.append(example)
            labels.append(label)

    dataset = Dataset.from_dict({"text": texts, "label": labels})
    model = SetFitModel.from_pretrained("sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")
    trainer = SetFitTrainer(
        model=model,
        train_dataset=dataset,
        text_column="text",
        label_column="label",
        num_iterations=10,
        batch_size=8,
        num_epochs=1,
    )
    trainer.train()

    output_dir = BACKEND_DIR / "models" / "intent_setfit"
    output_dir.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(str(output_dir))
    print(f"مدل در {output_dir} ذخیره شد.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
