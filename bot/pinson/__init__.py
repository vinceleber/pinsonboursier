"""Le Pinson Boursier — agent de contenu pour X (radar social investing).

Modules :
  config   : réglages (pinson.json) et chemins
  radar    : thermomètre du buzz, signaux précoces, vigilance, découvertes
  visuals  : images de marque (matplotlib) avec la mascotte Pinpin
  writer   : rédaction des brouillons (Claude API) + garde-fous, repli par gabarits
  xclient  : publication sur X (OAuth 1.0a, API v2)
  github   : brouillons dans une issue GitHub, approbation par commentaire
"""
