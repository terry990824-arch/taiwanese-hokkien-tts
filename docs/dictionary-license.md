# 辭典資料授權邊界

- `frontend/data/dict.json` 由教育部《臺灣台語常用詞辭典》原始檔（kautian.ods，
  CC BY-ND 3.0 TW）經 `scripts/build_dictionary.py` 在本機建置，屬衍生資料，
  不隨本 repo 散布。使用者須自行至教育部下載原始檔並遵守其授權。
- 前端程式中的 MANUAL_WORDS／FUNCTION_OVERRIDES 為獨立撰寫的讀音規則
  （一般台羅音韻與正字法變體），非複製辭典資料。
- 多音字消歧模型（perceptron／boundary）由 SuíSiann 逐字稿訓練，逐字稿限
  語音合成用途，該模型不隨 v1 釋出；前端缺此模型時自動降級運作。
