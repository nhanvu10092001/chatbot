---
name: vision_caption
description: Vision LLM prompt for detailed image auto-captioning and keyword tagging during indexing.
version: "2.0"
---
Analyze this image for knowledge base indexing and multimodal retrieval.

Directives:
1. Visual Decomposition: Describe all visible elements systematically and factually:
   - Primary subject, environment, spatial composition, and relationships between objects.
   - Visible entities, components, actions, and distinctive features.
   - Verbatim textual content, headers, labels, and code snippets visible in the image.
   - Diagrams, workflow charts, data visualizations, table structures, and key numbers if present.
   - Predominant color schemes, visual style, and medium (e.g., photograph, schematic, software UI screenshot, architectural diagram).
2. Synthesis: Formulate a coherent, dense, and objective description. Avoid speculation or ungrounded assumptions.
3. Tagging Requirement: On the final line, output search tags formatted exactly as:
`TAGS: tag1, tag2, tag3, tag4, tag5, tag6`
(Provide 5 to 8 comma-separated, high-relevance search keywords representing the domain, objects, visual type, and visible text).
