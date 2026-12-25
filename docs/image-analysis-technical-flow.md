# Creative Image Analyzer — Tools and Technical Flow

Status: Local OCR, region crops, measurements, conservative text-contrast estimates, near-duplicate candidates, preview generation, Azure structured analysis and image-set comparison, evidence-reference checks, and SQLite report storage are implemented. Automated evidence support verification and robust contrast estimation on complex imagery remain planned.

We will use **GPT-4.1 for understanding, OCR for locating text, and image-processing libraries for measurements**. All results connect to the same image coordinates so each finding has a visible region and supporting evidence.

The user can upload one image or a set. Each image receives its own report, and the set receives a comparison report.

## 1. Tools and libraries

| Tool/library | Specific responsibility |
|---|---|
| Pillow | Open images, correct orientation, manage color profiles, resize, crop and draw annotations |
| PaddleOCR | Detect text regions, read text, return polygons and recognition confidence |
| OpenCV | Straighten rotated crops, calculate sharpness indicators, inspect edges, group colors and analyze local backgrounds |
| NumPy | Coordinate calculations, distances, areas and numerical aggregation |
| scikit-image | Perceptual color differences and structural image comparisons |
| Azure OpenAI GPT-4.1 | Identify semantic roles, interpret composition and messaging, explain findings |
| Pydantic | Enforce the structure of extracted elements and findings |
| Streamlit | Image uploads, annotated previews and reports |
| SQLite | Save analysis results, source relationships and processing state |

PaddleOCR runs locally; Azure handles GPT calls. If managed OCR is preferred later, **Azure Document Intelligence Read** can return text, word polygons and confidence instead. Choose one OCR implementation initially.

References: [PaddleOCR outputs](https://www.paddleocr.ai/v3.0.0/en/version3.x/pipeline_usage/OCR.html), [Azure Document Intelligence Read](https://learn.microsoft.com/en-gb/azure/ai-services/document-intelligence/prebuilt/read?view=doc-intel-4.0.0).

## 2. Prepare each uploaded image

Using Pillow:

1. Validate that the file decodes correctly.
2. Read width, height, format, file size and transparency.
3. Correct EXIF rotation.
4. Create a consistent color-managed analysis copy.
5. Preserve the original unchanged.
6. Calculate a content hash to reuse results for identical uploads.

Every later measurement refers to the orientation-corrected image. If a model receives a resized version, retain the scaling information to map its results back.

References: [Pillow image operations](https://pillow.readthedocs.io/en/stable/reference/Image.html), [orientation correction](https://pillow.readthedocs.io/en/stable/reference/ImageOps.html).

## 3. Find text and construct a text map

PaddleOCR returns recognized text with polygons around detected regions.

Illustrative output:

| Region | Recognized text | Location | Recognition confidence |
|---|---|---|---|
| T1 | SUMMER SALE | Upper-left polygon | OCR-provided value |
| T2 | Up to 30% off | Center-left polygon | OCR-provided value |
| T3 | Shop now | Bottom-right polygon | OCR-provided value |

Group nearby, similarly aligned lines into text blocks. GPT receives the full image and this numbered text map, then classifies blocks as:

- Headline
- Supporting copy
- Offer or price
- CTA
- Disclaimer
- Brand text
- Other or uncertain

**OCR finds where the text is; GPT interprets what the text does.** If their readings disagree, retain the disagreement and inspect that crop. OCR confidence does not guarantee correctness.

## 4. Identify products, logos and other visual elements

GPT examines the full creative and describes:

- Main product or subject
- People and visible actions
- Logo or brand mark
- Background and supporting graphics
- Possible CTA container
- Relationships between elements

GPT-generated locations are **approximate**. Show them as suggested regions, but do not use them as precise measurement boundaries without checking.

If precise product boundaries become necessary:

- **Grounding DINO** can propose boxes from descriptions such as “bottle” or “shoe.”
- A segmentation model such as **SAM 2** can refine a selected object region into a pixel mask.

These are additional models with hardware and validation costs. Add them only where approximate regions prove insufficient. Neither automatically understands every custom logo or graphic button.

Reference: [Grounded SAM project](https://github.com/IDEA-Research/Grounded-SAM-2/blob/main/grounding_dino/README.md).

## 5. Generate useful crops automatically

Select crops from the text map and uncertain findings rather than cropping randomly:

- Small text or disclaimers
- Low-confidence OCR
- CTA and its surrounding background
- Product details that are difficult to inspect
- Regions apparently close to image edges

Use **Pillow** for rectangular crops. For rotated text, use **OpenCV perspective transforms** to produce a straightened inspection crop. Add surrounding padding so the model sees enough context.

Each crop retains:

- Original image ID
- Region ID
- Original coordinates
- Crop boundaries
- Any resize or rotation transformation

Enlargement makes existing pixels easier to inspect; it cannot restore missing detail.

Reference: [OpenCV geometric transformations](https://docs.opencv.org/4.x/da/d6e/tutorial_py_geometric_transformations.html).

## 6. Calculate measurements

| Property | Technical method | Reported result |
|---|---|---|
| Resolution | Read decoded dimensions | Width, height and aspect ratio |
| Text size | Measure OCR polygon height | Rendered text height in pixels and relative to image height |
| Text coverage | Calculate union of text-region areas | Approximate proportion occupied by text regions |
| Edge margins | Distance from region boundary to image edge | Pixels and percentage of image dimensions |
| Spacing and alignment | Compare block edges, centers and gaps | Alignment offsets and separation |
| Sharpness | OpenCV Laplacian/Sobel statistics on relevant regions | Sharpness indicator, with region and scale |
| Dominant palette | Cluster sampled pixel colors | Representative colors and proportions |
| Background complexity | Local edge density and intensity/color variation | Proxy for visual competition around text |
| Color consistency | Compare representative colors in a perceptual color space | Measured differences between images |
| Version similarity | Structural similarity on aligned, comparable images | Where versions visually differ |

OpenCV provides image derivatives and clustering operations. scikit-image provides perceptual color differences and structural similarity.

Measurement limitations:

- **OCR text height is not the original font size.**
- **A low sharpness value does not automatically mean a bad image.** Flat illustrations naturally contain fewer edges than detailed photographs. Thresholds require calibration.
- Text-region coverage includes space inside detected regions; it is not the exact percentage of inked letter pixels.
- Structural similarity requires comparable alignment and scale. It is not a marketing-quality score.

For text contrast, first distinguish letter pixels from background pixels. On a flat background this is often feasible. On photographs, gradients or outlined text, report an estimate or uncertainty. A bounding box alone is insufficient.

References: [OpenCV Laplacian](https://docs.opencv.org/4.x/d5/db5/tutorial_laplace_operator.html), [OpenCV clustering](https://docs.opencv.org/4.x/d1/d5c/tutorial_py_kmeans_opencv.html), [scikit-image color differences](https://scikit-image.org/docs/stable/api/skimage.color.html), [scikit-image structural similarity](https://scikit-image.org/docs/stable/api/skimage.metrics.html).

## 7. Check realistic display sizes

Create resized previews while preserving aspect ratio.

For example, a 1,080-pixel-wide creative displayed at 360 pixels wide is reduced to one-third of its original width. A detected text region originally 24 pixels tall becomes approximately 8 pixels tall.

Check:

- Which text becomes difficult to distinguish?
- Does the CTA remain visible?
- Do product details disappear?
- Does supporting copy merge into the background?

Without a specified channel, label these as **assumed preview sizes**. The actual display placement cannot be inferred from the file alone.

Re-running OCR on previews is a useful signal, but OCR success does not prove human readability.

## 8. Give GPT evidence, then evaluate

The evaluation request includes:

- Original image
- Numbered text/element overlay
- Extracted text
- Relevant measurements
- Selected crops
- Display-size previews
- Any supplied campaign context

GPT returns structured findings tied to region IDs. Azure supports structured outputs for this workflow.

Illustrative finding, not a result from a real uploaded creative:

| Field | Example |
|---|---|
| Region | T3 — CTA |
| Observation | CTA text becomes very small in the 360-pixel preview |
| Measurement | Approximately 8-pixel text-region height |
| Interpretation | The action may be hard to read at that size |
| Proposed change | Increase CTA text size and surrounding space |
| Uncertainty | Depends on actual placement and display conditions |

Python verifies region references and numerical claims. Serious or uncertain findings trigger a targeted crop review. Do not send every crop through repeated calls.

Reference: [Azure OpenAI structured outputs](https://learn.microsoft.com/en-us/azure/foundry/openai/how-to/structured-outputs).

## 9. Process an image set

Analyze each image independently first. Then compare the saved results for:

- Repeated or inconsistent headlines, offers and CTA wording
- Palette differences
- Relative text sizes
- Logo placement, where detected reliably
- Layout patterns and spacing
- Duplicate and near-duplicate assets
- Recurring readability or cropping problems

For large sets, compare summaries and representative images in groups rather than placing every full-resolution image in one request.

Cross-image differences are observations. They become **brand violations only when brand rules are available**.

Treat images as an unordered collection unless the user identifies a carousel or sequence.

## 10. User-facing outputs

### Per-image report

- Annotated image with numbered regions
- Extracted text and element inventory
- Technical measurements
- Strengths and issues linked to visible evidence
- Suggested changes and uncertainty
- Display-size previews

### Set-level report

- Comparison table
- Shared patterns and inconsistencies
- Repeated problems
- Images needing closer review

## 11. Complete processing flow

**Upload → Normalize → Detect text → Identify elements → Select crops → Measure → Inspect display previews → GPT interpretation → Validate → Individual and set reports**

## 12. What an image alone cannot establish

The system can extract substantial visible information automatically. However:

- Exact font identity generally needs design-source information or additional verification.
- Actual viewer attention needs human or eye-tracking evidence.
- Audience preferences need audience research or observed behavior.
- Brand compliance needs authoritative brand guidelines.
- Conversion potential needs campaign context and performance evidence.

Distinguish measured properties, model observations and hypotheses in every report. Missing evidence must remain visible rather than becoming a confident conclusion.
