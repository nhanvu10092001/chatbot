import json
import logging
import os
import time
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

import cv2
import numpy as np
import torch
import yaml
from PIL import Image

from .kie_backend import KIEBackend


class LayoutLMKIEBackend(KIEBackend):
    """
    KIE backend using LayoutXLM (LayoutLMv2-based) for Japanese document understanding.

    Supports two modes:
    1. Pre-trained XFUND model (amir22010/layoutxlm-xfund-ja) with generic labels
    2. Custom fine-tuned model with specific entity labels (e.g., ApplicantName, etc.)

    The model and labels are loaded directly from the checkpoint - no manual label building needed.
    """

    def __init__(self, config: Dict[str, Any]):
        super().__init__(config, "layoutlm")
        self.model = None
        self.tokenizer = None
        self.feature_extractor = None
        self.id2label = None
        self.label2id = None
        self.has_layoutlm = False
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    def initialize(self):
        """Initialize LayoutXLM model - supports both pre-trained and fine-tuned models."""
        if self.initialized:
            return

        try:
            from transformers import (
                LayoutLMv2ForTokenClassification,
                LayoutLMv2ImageProcessor,
                LayoutXLMTokenizerFast,
            )

            model_path = self.config.get("model_name", "microsoft/layoutxlm-base")

            label_mapping_path = self.config.get("label_mapping_path")
            if label_mapping_path and os.path.exists(label_mapping_path):
                with open(label_mapping_path, 'r') as f:
                    mapping = json.load(f)
                    self.label2id = mapping['label2id']
                    self.id2label = {int(k): v for k, v in mapping['id2label'].items()}

            try:
                self.tokenizer = LayoutXLMTokenizerFast.from_pretrained(model_path)
            except Exception as e:
                from transformers import LayoutXLMTokenizer
                self.tokenizer = LayoutXLMTokenizer.from_pretrained(model_path)

            try:
                self.feature_extractor = LayoutLMv2ImageProcessor.from_pretrained(model_path, apply_ocr=False)
            except Exception:
                self.feature_extractor = LayoutLMv2ImageProcessor.from_pretrained(
                    "microsoft/layoutxlm-base",
                    apply_ocr=False
                )

            self.model = LayoutLMv2ForTokenClassification.from_pretrained(model_path)
            self.model.to(self.device)
            self.model.eval()

            if self.id2label is None:
                self.id2label = self.model.config.id2label
                self.label2id = self.model.config.label2id
                if isinstance(list(self.id2label.keys())[0], str):
                    self.id2label = {int(k): v for k, v in self.id2label.items()}

            self.has_layoutlm = True
            self.initialized = True

        except Exception as e:
            import traceback
            traceback.print_exc()
            self.has_layoutlm = False
            self.model = None
            self.tokenizer = None
            self.feature_extractor = None
            self.initialized = True

    def extract_key_information(
        self,
        image: np.ndarray,
        ocr_results: List[Dict],
        image_name: str = "image",
    ) -> Tuple[Dict[str, Any], float, Dict[str, float]]:
        """
        Extract key information using LayoutXLM.
        """
        start_time = time.time()

        try:
            if not self.initialized:
                self.initialize()

            if not self.has_layoutlm or self.model is None or self.tokenizer is None:
                return (
                    {"error": "LayoutXLM model not available (check PyTorch version >= 2.4)"},
                    0.0,
                    {"extraction_time": time.time() - start_time, "total_time": time.time() - start_time},
                )

            words, boxes = self._prepare_words_boxes(ocr_results)
            if not words:
                return (
                    {"error": "No valid text/boxes for LayoutXLM."},
                    0.0,
                    {"extraction_time": time.time() - start_time, "total_time": time.time() - start_time},
                )

            if isinstance(image, np.ndarray):
                pil_img = Image.fromarray(image)
            else:
                pil_img = image

            width, height = pil_img.size

            norm_boxes = [self._normalize_box(b, width, height) for b in boxes]

            max_len = self.config.get("processing", {}).get("max_sequence_length", 512)

            encoding = self.tokenizer(
                words,
                boxes=norm_boxes,
                is_split_into_words=True,
                truncation=True,
                padding='max_length',
                max_length=max_len,
                return_tensors='pt',
            )

            image_encoding = self.feature_extractor(
                images=pil_img,
                return_tensors='pt',
            )

            inputs = {
                'input_ids': encoding['input_ids'].to(self.device),
                'attention_mask': encoding['attention_mask'].to(self.device),
                'bbox': encoding['bbox'].to(self.device),
                'image': image_encoding['pixel_values'].to(self.device),
            }

            with torch.no_grad():
                outputs = self.model(**inputs)
                logits = outputs.logits

            word_ids = encoding.word_ids()

            extracted_fields, avg_conf = self._decode_predictions(
                words, boxes, logits, word_ids
            )

        except Exception as e:
            import traceback
            traceback.print_exc()
            return (
                {"error": f"LayoutXLM extraction failed: {e}"},
                0.0,
                {"extraction_time": time.time() - start_time, "total_time": time.time() - start_time},
            )

        total_time = time.time() - start_time
        timing_info = {"extraction_time": total_time, "total_time": total_time}

        return extracted_fields, avg_conf, timing_info

    def _prepare_words_boxes(
        self, ocr_results: List[Dict[str, Any]]
    ) -> Tuple[List[str], List[List[int]]]:
        """Convert OCR results to lists of words and bounding boxes [x0, y0, x1, y1]."""
        words = []
        boxes = []

        for wd in ocr_results:
            text = (wd.get("text") or "").strip()
            bbox = wd.get("bbox", [])

            if not text or not bbox:
                continue

            if isinstance(bbox[0], (list, tuple)):
                xs = [p[0] for p in bbox]
                ys = [p[1] for p in bbox]
                box = [min(xs), min(ys), max(xs), max(ys)]
            else:
                box = bbox[:4]

            words.append(text)
            boxes.append(box)

        return words, boxes

    def _normalize_box(self, box, width, height):
        """Normalize bbox from pixel coordinates to [0, 1000] range."""
        if width == 0 or height == 0:
            return [0, 0, 0, 0]

        x0, y0, x1, y1 = box
        return [
            int(1000 * x0 / width),
            int(1000 * y0 / height),
            int(1000 * x1 / width),
            int(1000 * y1 / height),
        ]

    def _decode_predictions(
        self,
        words: List[str],
        boxes: List[List[int]],
        logits: torch.Tensor,
        word_ids: List[Optional[int]],
    ) -> Tuple[Dict[str, Any], float]:
        """
        Decode token-level predictions to word-level entities.

        Returns:
            Tuple of (extracted_fields dict, average confidence)
        """
        id2label = self.id2label
        if id2label is None:
            id2label = {i: f"LABEL_{i}" for i in range(logits.shape[-1])}

        probs = torch.nn.functional.softmax(logits, dim=-1)
        token_scores, token_label_ids = probs.max(dim=-1)
        token_scores = token_scores[0]
        token_label_ids = token_label_ids[0]

        num_words = len(words)
        word_best_label = [None] * num_words
        word_best_score = [0.0] * num_words

        for token_idx, w_id in enumerate(word_ids):
            if w_id is None:
                continue
            if w_id < 0 or w_id >= num_words:
                continue

            label_id = token_label_ids[token_idx].item()
            label = id2label.get(label_id, str(label_id))
            score = token_scores[token_idx].item()

            if (word_best_label[w_id] is None) or (score > word_best_score[w_id]):
                word_best_label[w_id] = label
                word_best_score[w_id] = score

        entities_by_type = {}
        current_entity = None

        def close_current():
            nonlocal current_entity, entities_by_type
            if current_entity is None:
                return
            etype = current_entity["type"]
            entities_by_type.setdefault(etype, []).append(current_entity)
            current_entity = None

        for idx, (word, box, label, score) in enumerate(
            zip(words, boxes, word_best_label, word_best_score)
        ):
            if not label or label == "O":
                close_current()
                continue

            if "-" in label:
                prefix, ent_type = label.split("-", 1)
            else:
                prefix, ent_type = "B", label

            prefix = prefix.upper()

            if prefix == "B" or current_entity is None or current_entity["type"] != ent_type:
                close_current()
                current_entity = {
                    "type": ent_type,
                    "words": [word],
                    "boxes": [box],
                    "scores": [score],
                }
            else:
                current_entity["words"].append(word)
                current_entity["boxes"].append(box)
                current_entity["scores"].append(score)

        close_current()

        extracted_fields = {
            "method": "layoutxlm",
            "processed_words": len(words),
            "num_entities": sum(len(v) for v in entities_by_type.values()),
        }

        confidences = []

        for ent_type, ent_list in entities_by_type.items():
            if len(ent_list) == 1:
                ent = ent_list[0]
                text_value = " ".join(ent["words"])

                xs = [b[0] for b in ent["boxes"]] + [b[2] for b in ent["boxes"]]
                ys = [b[1] for b in ent["boxes"]] + [b[3] for b in ent["boxes"]]
                merged_box = [min(xs), min(ys), max(xs), max(ys)] if xs else [0, 0, 0, 0]

                avg_score = float(sum(ent["scores"]) / len(ent["scores"]))
                confidences.append(avg_score)

                extracted_fields[ent_type] = {
                    "value": text_value,
                    "bbox": merged_box,
                    "confidence": avg_score,
                }
            else:
                extracted_fields[ent_type] = []
                for ent in ent_list:
                    text_value = " ".join(ent["words"])
                    xs = [b[0] for b in ent["boxes"]] + [b[2] for b in ent["boxes"]]
                    ys = [b[1] for b in ent["boxes"]] + [b[3] for b in ent["boxes"]]
                    merged_box = [min(xs), min(ys), max(xs), max(ys)] if xs else [0, 0, 0, 0]
                    avg_score = float(sum(ent["scores"]) / len(ent["scores"]))
                    confidences.append(avg_score)

                    extracted_fields[ent_type].append({
                        "value": text_value,
                        "bbox": merged_box,
                        "confidence": avg_score,
                    })

        avg_confidence = float(sum(confidences) / len(confidences)) if confidences else 0.0
        return extracted_fields, avg_confidence

    def load_checkpoint(self, checkpoint_path: str, label_mapping_path: str = None):
        """Load model from a checkpoint directory."""
        from transformers import (
            LayoutLMv2ForTokenClassification,
            LayoutLMv2ImageProcessor,
            LayoutXLMTokenizerFast,
        )

        if label_mapping_path and os.path.exists(label_mapping_path):
            with open(label_mapping_path, 'r') as f:
                mapping = json.load(f)
                self.label2id = mapping['label2id']
                self.id2label = {int(k): v for k, v in mapping['id2label'].items()}
        else:
            label_in_checkpoint = os.path.join(checkpoint_path, 'label_mapping.json')
            if os.path.exists(label_in_checkpoint):
                with open(label_in_checkpoint, 'r') as f:
                    mapping = json.load(f)
                    self.label2id = mapping['label2id']
                    self.id2label = {int(k): v for k, v in mapping['id2label'].items()}

        self.tokenizer = LayoutXLMTokenizerFast.from_pretrained(checkpoint_path)

        try:
            self.feature_extractor = LayoutLMv2ImageProcessor.from_pretrained(checkpoint_path, apply_ocr=False)
        except:
            self.feature_extractor = LayoutLMv2ImageProcessor.from_pretrained("microsoft/layoutxlm-base", apply_ocr=False)

        self.model = LayoutLMv2ForTokenClassification.from_pretrained(checkpoint_path)
        self.model.to(self.device)
        self.model.eval()

        if self.id2label is None:
            self.id2label = self.model.config.id2label
            self.label2id = self.model.config.label2id
            if isinstance(list(self.id2label.keys())[0], str):
                self.id2label = {int(k): v for k, v in self.id2label.items()}

        self.has_layoutlm = True
        self.initialized = True
        return self

    def train(
        self,
        train_path: str,
        val_path: str,
        images_dir: str,
        label_mapping_path: str,
        output_dir: str,
        base_model: str = "microsoft/layoutxlm-base",
        num_epochs: int = 10,
        batch_size: int = 2,
        learning_rate: float = 5e-5,
        max_seq_length: int = 512,
        warmup_ratio: float = 0.1,
        weight_decay: float = 0.01,
        fp16: bool = True,
        gradient_accumulation_steps: int = 4,
        save_steps: int = 100,
        eval_steps: int = 100,
        logging_steps: int = 10,
        resume_from_checkpoint: Optional[str] = None,
    ) -> Tuple[Any, Any]:
        """
        Train LayoutXLM for token classification on custom KIE dataset.

        Args:
            train_path: Path to training data (XFUND format JSON)
            val_path: Path to validation data (XFUND format JSON)
            images_dir: Directory containing document images
            label_mapping_path: Path to label_mapping.json
            output_dir: Output directory for model checkpoints
            base_model: Base model name (default: microsoft/layoutxlm-base)
            num_epochs: Number of training epochs
            batch_size: Batch size per device
            learning_rate: Learning rate
            max_seq_length: Maximum sequence length
            warmup_ratio: Warmup ratio for scheduler
            weight_decay: Weight decay for optimizer
            fp16: Use mixed precision training
            gradient_accumulation_steps: Gradient accumulation steps
            save_steps: Save checkpoint every N steps
            eval_steps: Evaluate every N steps
            logging_steps: Log every N steps
            resume_from_checkpoint: Path to checkpoint to resume from

        Returns:
            Tuple of (trainer, model)
        """
        from seqeval.metrics import f1_score, precision_score, recall_score
        from torch.utils.data import Dataset
        from transformers import (
            EvalPrediction,
            LayoutLMv2Config,
            LayoutLMv2ForTokenClassification,
            LayoutLMv2ImageProcessor,
            LayoutXLMTokenizerFast,
            Trainer,
            TrainingArguments,
        )
        from transformers.trainer_utils import get_last_checkpoint

        with open(label_mapping_path, 'r', encoding='utf-8') as f:
            label_mapping = json.load(f)

        label2id = label_mapping['label2id']
        id2label = {int(k): v for k, v in label_mapping['id2label'].items()}
        num_labels = len(label2id)

        tokenizer = LayoutXLMTokenizerFast.from_pretrained(base_model)
        feature_extractor = LayoutLMv2ImageProcessor(apply_ocr=False)

        config = LayoutLMv2Config.from_pretrained(
            base_model,
            num_labels=num_labels,
            id2label=id2label,
            label2id=label2id,
        )
        model = LayoutLMv2ForTokenClassification.from_pretrained(
            base_model,
            config=config,
            ignore_mismatched_sizes=True,
        )

        class XFUNDDataset(Dataset):
            def __init__(self, data_path, images_dir, tokenizer, feature_extractor,
                        label2id, max_seq_length=512):
                self.images_dir = images_dir
                self.tokenizer = tokenizer
                self.feature_extractor = feature_extractor
                self.label2id = label2id
                self.max_seq_length = max_seq_length

                with open(data_path, 'r', encoding='utf-8') as f:
                    self.documents = json.load(f)

            def __len__(self):
                return len(self.documents)

            def __getitem__(self, idx):
                doc = self.documents[idx]

                words, boxes, word_labels = [], [], []
                for word_info in doc['document']:
                    words.append(word_info['text'])
                    boxes.append(word_info['box'])
                    label = word_info.get('label', 'O')
                    word_labels.append(self.label2id.get(label, 0))

                if 'img' in doc and isinstance(doc['img'], dict):
                    image_fname = doc['img']['fname']
                else:
                    uid = doc.get('uid', doc.get('id', 'unknown'))
                    image_fname = f"{uid}.jpg"

                image_path = os.path.join(self.images_dir, image_fname)

                if os.path.exists(image_path):
                    image = Image.open(image_path).convert('RGB')
                else:
                    for ext in ['.png', '.jpeg', '.PNG', '.JPG']:
                        alt_path = image_path.rsplit('.', 1)[0] + ext
                        if os.path.exists(alt_path):
                            image = Image.open(alt_path).convert('RGB')
                            break
                    else:
                        image = Image.new('RGB', (224, 224), (255, 255, 255))

                encoding = self.tokenizer(
                    words, boxes=boxes, is_split_into_words=True,
                    truncation=True, padding='max_length',
                    max_length=self.max_seq_length, return_tensors='pt',
                )

                image_encoding = self.feature_extractor(images=image, return_tensors='pt')

                word_ids = encoding.word_ids()
                aligned_labels = []
                prev_word_idx = None
                for word_idx in word_ids:
                    if word_idx is None:
                        aligned_labels.append(-100)
                    elif word_idx != prev_word_idx:
                        aligned_labels.append(word_labels[word_idx] if word_idx < len(word_labels) else -100)
                    else:
                        aligned_labels.append(word_labels[word_idx] if word_idx < len(word_labels) else -100)
                    prev_word_idx = word_idx

                item = {
                    'input_ids': encoding['input_ids'].squeeze(0),
                    'attention_mask': encoding['attention_mask'].squeeze(0),
                    'bbox': encoding['bbox'].squeeze(0),
                    'labels': torch.tensor(aligned_labels, dtype=torch.long),
                }
                if 'pixel_values' in image_encoding:
                    item['image'] = image_encoding['pixel_values'].squeeze(0)

                return item

        class CustomTrainer(Trainer):
            def compute_loss(self, model, inputs, return_outputs=False, **kwargs):
                labels = inputs.pop('labels')
                outputs = model(**inputs)
                logits = outputs.logits

                loss_fct = torch.nn.CrossEntropyLoss()
                active_loss = inputs['attention_mask'].view(-1) == 1
                active_logits = logits.view(-1, model.config.num_labels)
                active_labels = torch.where(
                    labels.view(-1) != -100,
                    labels.view(-1),
                    torch.tensor(loss_fct.ignore_index).type_as(labels)
                )
                loss = loss_fct(active_logits, active_labels)
                return (loss, outputs) if return_outputs else loss

        def compute_metrics(p: EvalPrediction):
            predictions = np.argmax(p.predictions, axis=2)
            true_preds, true_labels = [], []

            for prediction, label in zip(predictions, p.label_ids):
                pred_tags, true_tags = [], []
                for pred, lab in zip(prediction, label):
                    if lab != -100:
                        pred_tags.append(id2label.get(pred, 'O'))
                        true_tags.append(id2label.get(lab, 'O'))
                true_preds.append(pred_tags)
                true_labels.append(true_tags)

            return {
                'precision': precision_score(true_labels, true_preds),
                'recall': recall_score(true_labels, true_preds),
                'f1': f1_score(true_labels, true_preds),
            }

        train_dataset = XFUNDDataset(train_path, images_dir, tokenizer, feature_extractor, label2id, max_seq_length)
        val_dataset = XFUNDDataset(val_path, images_dir, tokenizer, feature_extractor, label2id, max_seq_length)

        training_args = TrainingArguments(
            output_dir=output_dir,
            num_train_epochs=num_epochs,
            per_device_train_batch_size=batch_size,
            per_device_eval_batch_size=batch_size,
            gradient_accumulation_steps=gradient_accumulation_steps,
            learning_rate=learning_rate,
            warmup_ratio=warmup_ratio,
            weight_decay=weight_decay,
            fp16=fp16 and torch.cuda.is_available(),
            eval_strategy="steps",
            eval_steps=eval_steps,
            save_strategy="steps",
            save_steps=save_steps,
            save_total_limit=3,
            logging_steps=logging_steps,
            logging_dir=os.path.join(output_dir, 'logs'),
            load_best_model_at_end=True,
            metric_for_best_model="f1",
            greater_is_better=True,
            remove_unused_columns=False,
            report_to=["tensorboard"],
        )

        trainer = CustomTrainer(
            model=model,
            args=training_args,
            train_dataset=train_dataset,
            eval_dataset=val_dataset,
            compute_metrics=compute_metrics,
        )

        if resume_from_checkpoint is None:
            last_checkpoint = get_last_checkpoint(output_dir) if os.path.isdir(output_dir) else None
            if last_checkpoint:
                resume_from_checkpoint = last_checkpoint

        trainer.train(resume_from_checkpoint=resume_from_checkpoint)

        final_model_path = os.path.join(output_dir, 'final_model')
        trainer.save_model(final_model_path)
        tokenizer.save_pretrained(final_model_path)

        with open(os.path.join(final_model_path, 'label_mapping.json'), 'w') as f:
            json.dump(label_mapping, f, ensure_ascii=False, indent=2)

        eval_results = trainer.evaluate()

        self.model = model
        self.tokenizer = tokenizer
        self.feature_extractor = feature_extractor
        self.label2id = label2id
        self.id2label = id2label
        self.has_layoutlm = True

        return trainer, model

    def predict_single(
        self,
        image_path: str,
        words: List[str],
        boxes: List[List[int]],
        normalize_boxes: bool = True,
    ) -> List[Dict[str, Any]]:
        """
        Run inference on a single document.

        Args:
            image_path: Path to the document image
            words: List of OCR words
            boxes: List of bounding boxes [x1, y1, x2, y2]
            normalize_boxes: Whether to normalize boxes to 0-1000 range

        Returns:
            List of predictions with text, box, and predicted_label
        """
        if not self.initialized:
            self.initialize()

        if not self.has_layoutlm:
            raise RuntimeError("LayoutXLM model not available")

        image = Image.open(image_path).convert('RGB')
        width, height = image.size

        if normalize_boxes:
            normalized_boxes = [self._normalize_box(box, width, height) for box in boxes]
        else:
            normalized_boxes = boxes

        encoding = self.tokenizer(
            words,
            boxes=normalized_boxes,
            is_split_into_words=True,
            truncation=True,
            padding='max_length',
            max_length=512,
            return_tensors='pt',
        )

        image_encoding = self.feature_extractor(images=image, return_tensors='pt')

        inputs = {
            'input_ids': encoding['input_ids'].to(self.device),
            'attention_mask': encoding['attention_mask'].to(self.device),
            'bbox': encoding['bbox'].to(self.device),
            'image': image_encoding['pixel_values'].to(self.device),
        }

        with torch.no_grad():
            outputs = self.model(**inputs)
            predictions = outputs.logits.argmax(dim=-1).squeeze().cpu().tolist()

        word_ids = encoding.word_ids()
        results = []
        seen_word_ids = set()

        for idx, word_idx in enumerate(word_ids):
            if word_idx is None or word_idx in seen_word_ids:
                continue
            seen_word_ids.add(word_idx)

            if word_idx < len(words):
                pred_label = self.id2label.get(predictions[idx], 'O')
                results.append({
                    'text': words[word_idx],
                    'box': boxes[word_idx],
                    'predicted_label': pred_label,
                })

        return results

    def predict_from_xfund(
        self,
        xfund_doc: Dict[str, Any],
        images_dir: str,
    ) -> Tuple[List[Dict], List[Dict]]:
        """
        Run inference on an XFUND format document.

        Args:
            xfund_doc: Document in XFUND format
            images_dir: Directory containing images

        Returns:
            Tuple of (predictions, ground_truth)
        """
        uid = xfund_doc.get('uid', xfund_doc.get('id'))
        image_path = os.path.join(images_dir, f"{uid}.jpg")

        if not os.path.exists(image_path):
            for ext in ['.png', '.jpeg']:
                alt_path = os.path.join(images_dir, f"{uid}{ext}")
                if os.path.exists(alt_path):
                    image_path = alt_path
                    break

        words, boxes, ground_truth = [], [], []
        for word_info in xfund_doc['document']:
            words.append(word_info['text'])
            boxes.append(word_info['box'])
            ground_truth.append({
                'text': word_info['text'],
                'box': word_info['box'],
                'label': word_info.get('label', 'O'),
            })

        predictions = self.predict_single(image_path, words, boxes, normalize_boxes=False)
        return predictions, ground_truth

    def evaluate_dataset(
        self,
        data_path: str,
        images_dir: str,
        output_dir: Optional[str] = None,
        visualize: bool = False,
    ) -> Dict[str, Any]:
        """
        Evaluate model on an XFUND format dataset.

        Args:
            data_path: Path to XFUND format JSON file
            images_dir: Directory containing images
            output_dir: Optional directory to save visualizations
            visualize: Whether to save visualizations

        Returns:
            Evaluation metrics dictionary
        """
        from seqeval.metrics import (
            classification_report,
            f1_score,
            precision_score,
            recall_score,
        )

        if not self.initialized:
            self.initialize()

        with open(data_path, 'r', encoding='utf-8') as f:
            documents = json.load(f)

        all_true_labels = []
        all_pred_labels = []

        for i, doc in enumerate(documents):
            predictions, ground_truth = self.predict_from_xfund(doc, images_dir)

            true_labels = [gt['label'] for gt in ground_truth]
            pred_labels = [p['predicted_label'] for p in predictions]

            all_true_labels.append(true_labels)
            all_pred_labels.append(pred_labels)

            if visualize and output_dir:
                uid = doc.get('uid', doc.get('id'))
                image_path = os.path.join(images_dir, f"{uid}.jpg")
                if os.path.exists(image_path):
                    vis_path = os.path.join(output_dir, f"kie_{uid}_layoutxlm.jpg")
                    self.visualize_predictions(image_path, predictions, vis_path, normalized_boxes=False)

        precision = precision_score(all_true_labels, all_pred_labels)
        recall = recall_score(all_true_labels, all_pred_labels)
        f1 = f1_score(all_true_labels, all_pred_labels)

        return {
            'precision': precision,
            'recall': recall,
            'f1': f1,
            'num_documents': len(documents),
        }

    def visualize_predictions(
        self,
        image_path: str,
        predictions: List[Dict],
        output_path: str,
        normalized_boxes: bool = True,
        show_legend: bool = True,
        line_width: int = 2,
        font_size: int = 12,
    ) -> str:
        """
        Visualize predictions on the document image.

        Args:
            image_path: Path to the original image
            predictions: List of predictions with text, box, predicted_label
            output_path: Path to save the visualization
            normalized_boxes: Whether boxes are normalized (0-1000) or pixel coords
            show_legend: Whether to show a legend
            line_width: Width of bounding box lines
            font_size: Font size for labels

        Returns:
            Path to saved visualization
        """
        from PIL import ImageDraw, ImageFont

        ENTITY_COLORS = {
            'ApplicantName': (255, 0, 0),
            'ApplicantAddress': (0, 128, 0),
            'ApplycantPostalCode': (0, 0, 255),
            'ApplycantPhoneNumbers': (255, 165, 0),
            'ApplycantNameByKatakana': (255, 0, 255),
            'RepresentativeFullName': (0, 255, 255),
            'RepresentativeAddress': (128, 0, 128),
            'RepresentativePostalCode': (255, 192, 203),
            'RepresentativePhoneNumber': (165, 42, 42),
            'RepresentativeDegree': (0, 128, 128),
            'ConstructionSupervisorFullName': (50, 205, 50),
            'DesignerFullName': (147, 112, 219),
            'DesignerAddress': (255, 99, 71),
        }
        DEFAULT_COLOR = (100, 100, 100)

        def get_entity_color(label):
            if label == 'O':
                return (200, 200, 200)
            entity_type = label[2:] if label.startswith(('B-', 'I-')) else label
            return ENTITY_COLORS.get(entity_type, DEFAULT_COLOR)

        image = Image.open(image_path).convert('RGB')
        width, height = image.size
        draw = ImageDraw.Draw(image)

        try:
            for font_path in [
                '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
                '/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf',
            ]:
                if os.path.exists(font_path):
                    font = ImageFont.truetype(font_path, font_size)
                    break
            else:
                font = ImageFont.load_default()
        except:
            font = ImageFont.load_default()

        label_colors = {}

        for pred in predictions:
            label = pred['predicted_label']
            if label == 'O':
                continue

            box = pred['box']
            if normalized_boxes:
                x1, y1 = int(box[0] * width / 1000), int(box[1] * height / 1000)
                x2, y2 = int(box[2] * width / 1000), int(box[3] * height / 1000)
            else:
                x1, y1, x2, y2 = box

            color = get_entity_color(label)
            label_colors[label] = color

            draw.rectangle([x1, y1, x2, y2], outline=color, width=line_width)

            label_text = label.replace('B-', '').replace('I-', '')[:15]
            text_bbox = draw.textbbox((x1, y1 - font_size - 2), label_text, font=font)
            draw.rectangle([text_bbox[0] - 2, text_bbox[1] - 2, text_bbox[2] + 2, text_bbox[3] + 2], fill=color)
            draw.text((x1, y1 - font_size - 2), label_text, fill=(255, 255, 255), font=font)

        if show_legend and label_colors:
            legend_x, legend_y = 10, 10
            overlay = Image.new('RGBA', image.size, (0, 0, 0, 0))
            overlay_draw = ImageDraw.Draw(overlay)
            overlay_draw.rectangle(
                [5, 5, 255, 5 + len(label_colors) * 20 + 10],
                fill=(255, 255, 255, 200)
            )
            image = Image.alpha_composite(image.convert('RGBA'), overlay).convert('RGB')
            draw = ImageDraw.Draw(image)

            for i, (label, color) in enumerate(sorted(label_colors.items())):
                y = legend_y + i * 20
                draw.rectangle([legend_x, y, legend_x + 15, y + 15], fill=color, outline=(0, 0, 0))
                label_text = label.replace('B-', '').replace('I-', '')
                draw.text((legend_x + 20, y), label_text, fill=(0, 0, 0), font=font)

        os.makedirs(os.path.dirname(output_path) if os.path.dirname(output_path) else '.', exist_ok=True)
        image.save(output_path, quality=95)
        return output_path

    def get_entities_grouped(self, predictions: List[Dict]) -> Dict[str, List[str]]:
        """
        Group predictions by entity type.

        Args:
            predictions: List of predictions from predict_single

        Returns:
            Dictionary mapping entity types to list of text values
        """
        grouped = {}
        for pred in predictions:
            label = pred['predicted_label']
            if label == 'O':
                continue
            entity_type = label[2:] if label.startswith(('B-', 'I-')) else label
            if entity_type not in grouped:
                grouped[entity_type] = []
            grouped[entity_type].append(pred['text'])
        return grouped
