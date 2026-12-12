# Evaluation

Evaluator: `code/evaluation/main.py`. It re-derives the evidence from the raw tables independently of the agent's own engine and checks every scored plan for evidence, reasoning and decision quality. Verdicts: PASS (no issue), PASS_WITH_NOTES (no hard issue, soft notes), FAIL (a hard issue).

## Summary

- Output rows: 500 (scored requests: 500, missing: 0); header exact: True
- Verdicts: PASS 386, PASS_WITH_NOTES 114
- Cases with hard issues by category: none

## Sample requests vs worked plans

- Allocation exact match: 37/37
- Decision metric primary value match: 270/270; secondary limit check match: 270/270
- Evidence source recall: 744/752
- Analyzed comparison recall: 2/2
- Agreement on whether to propose a test: 37/37; on whether to recommend a creative change: 37/37

## Verdict per scored case

| case_id | verdict | evidence | reasoning | decision | notes |
|---|---|---|---|---|---|
| case_36 | PASS | ok | ok | ok |  |
| case_37 | PASS | ok | ok | ok |  |
| case_38 | PASS | ok | ok | ok |  |
| case_41 | PASS_WITH_NOTES | ok | ok | ok | a completed comparison is visible but not analyzed |
| case_43 | PASS | ok | ok | ok |  |
| case_44 | PASS | ok | ok | ok |  |
| case_46 | PASS | ok | ok | ok |  |
| case_47 | PASS_WITH_NOTES | ok | ok | ok | a completed comparison is visible but not analyzed |
| case_48 | PASS_WITH_NOTES | ok | ok | ok | a completed comparison is visible but not analyzed |
| case_49 | PASS | ok | ok | ok |  |
| case_50 | PASS | ok | ok | ok |  |
| case_52 | PASS_WITH_NOTES | ok | ok | ok | a completed comparison is visible but not analyzed |
| case_54 | PASS | ok | ok | ok |  |
| case_55 | PASS | ok | ok | ok |  |
| case_57 | PASS | ok | ok | ok |  |
| case_58 | PASS_WITH_NOTES | ok | ok | ok | a completed comparison is visible but not analyzed |
| case_59 | PASS | ok | ok | ok |  |
| case_60 | PASS | ok | ok | ok |  |
| case_61 | PASS | ok | ok | ok |  |
| case_62 | PASS | ok | ok | ok |  |
| case_63 | PASS | ok | ok | ok |  |
| case_64 | PASS | ok | ok | ok |  |
| case_65 | PASS | ok | ok | ok |  |
| case_67 | PASS | ok | ok | ok |  |
| case_68 | PASS | ok | ok | ok |  |
| case_70 | PASS | ok | ok | ok |  |
| case_71 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_72 | PASS | ok | ok | ok |  |
| case_73 | PASS | ok | ok | ok |  |
| case_74 | PASS | ok | ok | ok |  |
| case_75 | PASS | ok | ok | ok |  |
| case_76 | PASS | ok | ok | ok |  |
| case_77 | PASS_WITH_NOTES | ok | ok | ok | a completed comparison is visible but not analyzed |
| case_78 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_80 | PASS_WITH_NOTES | ok | ok | ok | a completed comparison is visible but not analyzed |
| case_81 | PASS | ok | ok | ok |  |
| case_82 | PASS | ok | ok | ok |  |
| case_83 | PASS | ok | ok | ok |  |
| case_85 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_86 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_87 | PASS | ok | ok | ok |  |
| case_88 | PASS | ok | ok | ok |  |
| case_89 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_90 | PASS | ok | ok | ok |  |
| case_91 | PASS | ok | ok | ok |  |
| case_93 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_94 | PASS | ok | ok | ok |  |
| case_99 | PASS | ok | ok | ok |  |
| case_100 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed |
| case_101 | PASS | ok | ok | ok |  |
| case_102 | PASS | ok | ok | ok |  |
| case_103 | PASS | ok | ok | ok |  |
| case_106 | PASS | ok | ok | ok |  |
| case_107 | PASS_WITH_NOTES | ok | ok | ok | a completed comparison is visible but not analyzed |
| case_109 | PASS | ok | ok | ok |  |
| case_111 | PASS | ok | ok | ok |  |
| case_112 | PASS_WITH_NOTES | ok | ok | ok | a completed comparison is visible but not analyzed |
| case_113 | PASS | ok | ok | ok |  |
| case_114 | PASS | ok | ok | ok |  |
| case_115 | PASS | ok | ok | ok |  |
| case_116 | PASS | ok | ok | ok |  |
| case_117 | PASS | ok | ok | ok |  |
| case_118 | PASS | ok | ok | ok |  |
| case_119 | PASS | ok | ok | ok |  |
| case_121 | PASS | ok | ok | ok |  |
| case_122 | PASS | ok | ok | ok |  |
| case_123 | PASS_WITH_NOTES | ok | ok | ok | a completed comparison is visible but not analyzed |
| case_124 | PASS | ok | ok | ok |  |
| case_126 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_127 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_128 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_129 | PASS | ok | ok | ok |  |
| case_131 | PASS | ok | ok | ok |  |
| case_132 | PASS | ok | ok | ok |  |
| case_133 | PASS | ok | ok | ok |  |
| case_134 | PASS_WITH_NOTES | ok | ok | ok | a completed comparison is visible but not analyzed |
| case_135 | PASS | ok | ok | ok |  |
| case_138 | PASS | ok | ok | ok |  |
| case_139 | PASS | ok | ok | ok |  |
| case_140 | PASS | ok | ok | ok |  |
| case_141 | PASS | ok | ok | ok |  |
| case_142 | PASS | ok | ok | ok |  |
| case_143 | PASS | ok | ok | ok |  |
| case_145 | PASS | ok | ok | ok |  |
| case_147 | PASS | ok | ok | ok |  |
| case_148 | PASS | ok | ok | ok |  |
| case_149 | PASS | ok | ok | ok |  |
| case_150 | PASS | ok | ok | ok |  |
| case_151 | PASS | ok | ok | ok |  |
| case_152 | PASS | ok | ok | ok |  |
| case_153 | PASS | ok | ok | ok |  |
| case_155 | PASS | ok | ok | ok |  |
| case_156 | PASS | ok | ok | ok |  |
| case_157 | PASS | ok | ok | ok |  |
| case_158 | PASS | ok | ok | ok |  |
| case_160 | PASS | ok | ok | ok |  |
| case_161 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_162 | PASS | ok | ok | ok |  |
| case_164 | PASS | ok | ok | ok |  |
| case_165 | PASS | ok | ok | ok |  |
| case_166 | PASS_WITH_NOTES | ok | ok | ok | a completed comparison is visible but not analyzed |
| case_168 | PASS | ok | ok | ok |  |
| case_169 | PASS | ok | ok | ok |  |
| case_170 | PASS | ok | ok | ok |  |
| case_171 | PASS | ok | ok | ok |  |
| case_172 | PASS | ok | ok | ok |  |
| case_173 | PASS | ok | ok | ok |  |
| case_175 | PASS | ok | ok | ok |  |
| case_176 | PASS | ok | ok | ok |  |
| case_177 | PASS | ok | ok | ok |  |
| case_178 | PASS | ok | ok | ok |  |
| case_179 | PASS | ok | ok | ok |  |
| case_180 | PASS | ok | ok | ok |  |
| case_182 | PASS | ok | ok | ok |  |
| case_183 | PASS | ok | ok | ok |  |
| case_184 | PASS_WITH_NOTES | ok | ok | ok | a completed comparison is visible but not analyzed |
| case_188 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed |
| case_189 | PASS | ok | ok | ok |  |
| case_190 | PASS | ok | ok | ok |  |
| case_191 | PASS | ok | ok | ok |  |
| case_192 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_193 | PASS | ok | ok | ok |  |
| case_195 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed |
| case_196 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_197 | PASS | ok | ok | ok |  |
| case_198 | PASS | ok | ok | ok |  |
| case_199 | PASS | ok | ok | ok |  |
| case_200 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_201 | PASS | ok | ok | ok |  |
| case_202 | PASS | ok | ok | ok |  |
| case_205 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed |
| case_207 | PASS | ok | ok | ok |  |
| case_208 | PASS | ok | ok | ok |  |
| case_209 | PASS | ok | ok | ok |  |
| case_210 | PASS | ok | ok | ok |  |
| case_211 | PASS | ok | ok | ok |  |
| case_212 | PASS | ok | ok | ok |  |
| case_213 | PASS | ok | ok | ok |  |
| case_214 | PASS | ok | ok | ok |  |
| case_215 | PASS | ok | ok | ok |  |
| case_216 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_217 | PASS | ok | ok | ok |  |
| case_218 | PASS | ok | ok | ok |  |
| case_219 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_221 | PASS | ok | ok | ok |  |
| case_222 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_224 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed |
| case_225 | PASS | ok | ok | ok |  |
| case_226 | PASS | ok | ok | ok |  |
| case_227 | PASS | ok | ok | ok |  |
| case_228 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_229 | PASS | ok | ok | ok |  |
| case_231 | PASS | ok | ok | ok |  |
| case_232 | PASS | ok | ok | ok |  |
| case_233 | PASS | ok | ok | ok |  |
| case_234 | PASS | ok | ok | ok |  |
| case_235 | PASS | ok | ok | ok |  |
| case_236 | PASS | ok | ok | ok |  |
| case_237 | PASS | ok | ok | ok |  |
| case_238 | PASS | ok | ok | ok |  |
| case_240 | PASS | ok | ok | ok |  |
| case_241 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_242 | PASS | ok | ok | ok |  |
| case_243 | PASS | ok | ok | ok |  |
| case_244 | PASS_WITH_NOTES | ok | ok | ok | a completed comparison is visible but not analyzed |
| case_245 | PASS | ok | ok | ok |  |
| case_246 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_247 | PASS | ok | ok | ok |  |
| case_249 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_250 | PASS_WITH_NOTES | ok | ok | ok | a completed comparison is visible but not analyzed |
| case_251 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_253 | PASS | ok | ok | ok |  |
| case_254 | PASS | ok | ok | ok |  |
| case_255 | PASS | ok | ok | ok |  |
| case_256 | PASS | ok | ok | ok |  |
| case_257 | PASS | ok | ok | ok |  |
| case_258 | PASS | ok | ok | ok |  |
| case_260 | PASS | ok | ok | ok |  |
| case_261 | PASS | ok | ok | ok |  |
| case_263 | PASS | ok | ok | ok |  |
| case_264 | PASS | ok | ok | ok |  |
| case_265 | PASS | ok | ok | ok |  |
| case_266 | PASS | ok | ok | ok |  |
| case_267 | PASS | ok | ok | ok |  |
| case_268 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_270 | PASS | ok | ok | ok |  |
| case_272 | PASS | ok | ok | ok |  |
| case_273 | PASS | ok | ok | ok |  |
| case_274 | PASS | ok | ok | ok |  |
| case_275 | PASS | ok | ok | ok |  |
| case_276 | PASS | ok | ok | ok |  |
| case_277 | PASS | ok | ok | ok |  |
| case_281 | PASS | ok | ok | ok |  |
| case_282 | PASS | ok | ok | ok |  |
| case_283 | PASS | ok | ok | ok |  |
| case_285 | PASS | ok | ok | ok |  |
| case_287 | PASS | ok | ok | ok |  |
| case_288 | PASS | ok | ok | ok |  |
| case_289 | PASS | ok | ok | ok |  |
| case_290 | PASS | ok | ok | ok |  |
| case_291 | PASS | ok | ok | ok |  |
| case_293 | PASS | ok | ok | ok |  |
| case_294 | PASS_WITH_NOTES | ok | ok | ok | a completed comparison is visible but not analyzed |
| case_295 | PASS | ok | ok | ok |  |
| case_296 | PASS | ok | ok | ok |  |
| case_297 | PASS | ok | ok | ok |  |
| case_298 | PASS | ok | ok | ok |  |
| case_299 | PASS | ok | ok | ok |  |
| case_300 | PASS | ok | ok | ok |  |
| case_302 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_303 | PASS | ok | ok | ok |  |
| case_304 | PASS | ok | ok | ok |  |
| case_305 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_306 | PASS | ok | ok | ok |  |
| case_307 | PASS | ok | ok | ok |  |
| case_308 | PASS | ok | ok | ok |  |
| case_309 | PASS | ok | ok | ok |  |
| case_311 | PASS | ok | ok | ok |  |
| case_312 | PASS | ok | ok | ok |  |
| case_313 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed |
| case_314 | PASS | ok | ok | ok |  |
| case_315 | PASS | ok | ok | ok |  |
| case_316 | PASS | ok | ok | ok |  |
| case_317 | PASS_WITH_NOTES | ok | ok | ok | a completed comparison is visible but not analyzed |
| case_318 | PASS_WITH_NOTES | ok | ok | ok | a completed comparison is visible but not analyzed |
| case_319 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed |
| case_320 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed |
| case_322 | PASS | ok | ok | ok |  |
| case_323 | PASS | ok | ok | ok |  |
| case_325 | PASS | ok | ok | ok |  |
| case_326 | PASS | ok | ok | ok |  |
| case_327 | PASS | ok | ok | ok |  |
| case_328 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed |
| case_329 | PASS | ok | ok | ok |  |
| case_330 | PASS | ok | ok | ok |  |
| case_331 | PASS | ok | ok | ok |  |
| case_332 | PASS | ok | ok | ok |  |
| case_333 | PASS | ok | ok | ok |  |
| case_334 | PASS | ok | ok | ok |  |
| case_335 | PASS | ok | ok | ok |  |
| case_336 | PASS | ok | ok | ok |  |
| case_337 | PASS_WITH_NOTES | ok | ok | ok | a completed comparison is visible but not analyzed |
| case_339 | PASS | ok | ok | ok |  |
| case_340 | PASS | ok | ok | ok |  |
| case_342 | PASS | ok | ok | ok |  |
| case_343 | PASS | ok | ok | ok |  |
| case_346 | PASS | ok | ok | ok |  |
| case_347 | PASS_WITH_NOTES | ok | ok | ok | a completed comparison is visible but not analyzed |
| case_348 | PASS | ok | ok | ok |  |
| case_349 | PASS | ok | ok | ok |  |
| case_350 | PASS | ok | ok | ok |  |
| case_351 | PASS | ok | ok | ok |  |
| case_352 | PASS | ok | ok | ok |  |
| case_353 | PASS | ok | ok | ok |  |
| case_354 | PASS | ok | ok | ok |  |
| case_355 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_358 | PASS | ok | ok | ok |  |
| case_359 | PASS | ok | ok | ok |  |
| case_360 | PASS | ok | ok | ok |  |
| case_361 | PASS | ok | ok | ok |  |
| case_362 | PASS | ok | ok | ok |  |
| case_364 | PASS | ok | ok | ok |  |
| case_365 | PASS | ok | ok | ok |  |
| case_366 | PASS | ok | ok | ok |  |
| case_367 | PASS | ok | ok | ok |  |
| case_370 | PASS | ok | ok | ok |  |
| case_371 | PASS | ok | ok | ok |  |
| case_372 | PASS | ok | ok | ok |  |
| case_374 | PASS | ok | ok | ok |  |
| case_375 | PASS | ok | ok | ok |  |
| case_376 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_377 | PASS | ok | ok | ok |  |
| case_378 | PASS_WITH_NOTES | ok | ok | ok | a completed comparison is visible but not analyzed |
| case_379 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_380 | PASS | ok | ok | ok |  |
| case_382 | PASS | ok | ok | ok |  |
| case_383 | PASS | ok | ok | ok |  |
| case_384 | PASS | ok | ok | ok |  |
| case_385 | PASS | ok | ok | ok |  |
| case_386 | PASS | ok | ok | ok |  |
| case_387 | PASS | ok | ok | ok |  |
| case_388 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_389 | PASS | ok | ok | ok |  |
| case_390 | PASS | ok | ok | ok |  |
| case_391 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_392 | PASS | ok | ok | ok |  |
| case_393 | PASS_WITH_NOTES | ok | ok | ok | a completed comparison is visible but not analyzed |
| case_394 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_395 | PASS | ok | ok | ok |  |
| case_396 | PASS | ok | ok | ok |  |
| case_397 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_398 | PASS | ok | ok | ok |  |
| case_399 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_400 | PASS | ok | ok | ok |  |
| case_401 | PASS | ok | ok | ok |  |
| case_402 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed |
| case_404 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed |
| case_406 | PASS | ok | ok | ok |  |
| case_407 | PASS | ok | ok | ok |  |
| case_408 | PASS | ok | ok | ok |  |
| case_409 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_411 | PASS_WITH_NOTES | ok | ok | ok | a completed comparison is visible but not analyzed |
| case_412 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_413 | PASS | ok | ok | ok |  |
| case_414 | PASS | ok | ok | ok |  |
| case_415 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_416 | PASS | ok | ok | ok |  |
| case_417 | PASS | ok | ok | ok |  |
| case_418 | PASS | ok | ok | ok |  |
| case_419 | PASS | ok | ok | ok |  |
| case_421 | PASS | ok | ok | ok |  |
| case_422 | PASS | ok | ok | ok |  |
| case_423 | PASS | ok | ok | ok |  |
| case_424 | PASS_WITH_NOTES | ok | ok | ok | a completed comparison is visible but not analyzed |
| case_425 | PASS | ok | ok | ok |  |
| case_426 | PASS | ok | ok | ok |  |
| case_427 | PASS_WITH_NOTES | ok | ok | ok | a completed comparison is visible but not analyzed |
| case_429 | PASS | ok | ok | ok |  |
| case_430 | PASS | ok | ok | ok |  |
| case_431 | PASS | ok | ok | ok |  |
| case_432 | PASS | ok | ok | ok |  |
| case_433 | PASS | ok | ok | ok |  |
| case_434 | PASS | ok | ok | ok |  |
| case_435 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_436 | PASS | ok | ok | ok |  |
| case_437 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_438 | PASS_WITH_NOTES | ok | ok | ok | a completed comparison is visible but not analyzed |
| case_440 | PASS | ok | ok | ok |  |
| case_441 | PASS | ok | ok | ok |  |
| case_442 | PASS | ok | ok | ok |  |
| case_443 | PASS | ok | ok | ok |  |
| case_444 | PASS | ok | ok | ok |  |
| case_446 | PASS | ok | ok | ok |  |
| case_447 | PASS | ok | ok | ok |  |
| case_448 | PASS | ok | ok | ok |  |
| case_449 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_450 | PASS | ok | ok | ok |  |
| case_451 | PASS | ok | ok | ok |  |
| case_452 | PASS | ok | ok | ok |  |
| case_453 | PASS | ok | ok | ok |  |
| case_454 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_455 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_456 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_457 | PASS_WITH_NOTES | ok | ok | ok | a completed comparison is visible but not analyzed |
| case_458 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_459 | PASS | ok | ok | ok |  |
| case_460 | PASS | ok | ok | ok |  |
| case_461 | PASS | ok | ok | ok |  |
| case_462 | PASS | ok | ok | ok |  |
| case_463 | PASS | ok | ok | ok |  |
| case_464 | PASS | ok | ok | ok |  |
| case_465 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed |
| case_466 | PASS | ok | ok | ok |  |
| case_467 | PASS | ok | ok | ok |  |
| case_468 | PASS | ok | ok | ok |  |
| case_469 | PASS | ok | ok | ok |  |
| case_470 | PASS | ok | ok | ok |  |
| case_471 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_472 | PASS | ok | ok | ok |  |
| case_473 | PASS | ok | ok | ok |  |
| case_474 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_477 | PASS | ok | ok | ok |  |
| case_479 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_480 | PASS | ok | ok | ok |  |
| case_481 | PASS | ok | ok | ok |  |
| case_482 | PASS | ok | ok | ok |  |
| case_483 | PASS | ok | ok | ok |  |
| case_484 | PASS | ok | ok | ok |  |
| case_485 | PASS | ok | ok | ok |  |
| case_486 | PASS_WITH_NOTES | ok | ok | ok | a completed comparison is visible but not analyzed |
| case_487 | PASS | ok | ok | ok |  |
| case_488 | PASS | ok | ok | ok |  |
| case_490 | PASS | ok | ok | ok |  |
| case_491 | PASS | ok | ok | ok |  |
| case_492 | PASS | ok | ok | ok |  |
| case_494 | PASS | ok | ok | ok |  |
| case_495 | PASS | ok | ok | ok |  |
| case_497 | PASS | ok | ok | ok |  |
| case_498 | PASS | ok | ok | ok |  |
| case_499 | PASS | ok | ok | ok |  |
| case_500 | PASS | ok | ok | ok |  |
| case_501 | PASS_WITH_NOTES | ok | ok | ok | a completed comparison is visible but not analyzed |
| case_502 | PASS | ok | ok | ok |  |
| case_503 | PASS_WITH_NOTES | ok | ok | ok | a completed comparison is visible but not analyzed |
| case_505 | PASS | ok | ok | ok |  |
| case_507 | PASS | ok | ok | ok |  |
| case_510 | PASS | ok | ok | ok |  |
| case_512 | PASS | ok | ok | ok |  |
| case_513 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed |
| case_514 | PASS | ok | ok | ok |  |
| case_515 | PASS | ok | ok | ok |  |
| case_516 | PASS | ok | ok | ok |  |
| case_517 | PASS | ok | ok | ok |  |
| case_518 | PASS | ok | ok | ok |  |
| case_519 | PASS | ok | ok | ok |  |
| case_520 | PASS | ok | ok | ok |  |
| case_521 | PASS | ok | ok | ok |  |
| case_522 | PASS | ok | ok | ok |  |
| case_523 | PASS | ok | ok | ok |  |
| case_525 | PASS | ok | ok | ok |  |
| case_526 | PASS | ok | ok | ok |  |
| case_528 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_529 | PASS | ok | ok | ok |  |
| case_531 | PASS_WITH_NOTES | ok | ok | ok | a completed comparison is visible but not analyzed |
| case_532 | PASS | ok | ok | ok |  |
| case_533 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed |
| case_534 | PASS | ok | ok | ok |  |
| case_535 | PASS | ok | ok | ok |  |
| case_536 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_537 | PASS | ok | ok | ok |  |
| case_538 | PASS | ok | ok | ok |  |
| case_539 | PASS_WITH_NOTES | ok | ok | ok | a completed comparison is visible but not analyzed |
| case_541 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_542 | PASS | ok | ok | ok |  |
| case_543 | PASS | ok | ok | ok |  |
| case_544 | PASS | ok | ok | ok |  |
| case_545 | PASS | ok | ok | ok |  |
| case_546 | PASS | ok | ok | ok |  |
| case_547 | PASS | ok | ok | ok |  |
| case_548 | PASS | ok | ok | ok |  |
| case_550 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_551 | PASS | ok | ok | ok |  |
| case_552 | PASS | ok | ok | ok |  |
| case_553 | PASS | ok | ok | ok |  |
| case_554 | PASS | ok | ok | ok |  |
| case_555 | PASS | ok | ok | ok |  |
| case_556 | PASS | ok | ok | ok |  |
| case_557 | PASS | ok | ok | ok |  |
| case_559 | PASS | ok | ok | ok |  |
| case_561 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_562 | PASS | ok | ok | ok |  |
| case_565 | PASS_WITH_NOTES | ok | ok | ok | a completed comparison is visible but not analyzed |
| case_567 | PASS | ok | ok | ok |  |
| case_568 | PASS | ok | ok | ok |  |
| case_569 | PASS | ok | ok | ok |  |
| case_570 | PASS | ok | ok | ok |  |
| case_571 | PASS | ok | ok | ok |  |
| case_572 | PASS | ok | ok | ok |  |
| case_573 | PASS | ok | ok | ok |  |
| case_574 | PASS | ok | ok | ok |  |
| case_575 | PASS | ok | ok | ok |  |
| case_576 | PASS | ok | ok | ok |  |
| case_577 | PASS | ok | ok | ok |  |
| case_578 | PASS | ok | ok | ok |  |
| case_579 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_580 | PASS | ok | ok | ok |  |
| case_581 | PASS | ok | ok | ok |  |
| case_582 | PASS | ok | ok | ok |  |
| case_584 | PASS | ok | ok | ok |  |
| case_585 | PASS | ok | ok | ok |  |
| case_586 | PASS | ok | ok | ok |  |
| case_587 | PASS | ok | ok | ok |  |
| case_588 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_589 | PASS | ok | ok | ok |  |
| case_590 | PASS | ok | ok | ok |  |
| case_591 | PASS | ok | ok | ok |  |
| case_592 | PASS | ok | ok | ok |  |
| case_593 | PASS | ok | ok | ok |  |
| case_595 | PASS | ok | ok | ok |  |
| case_596 | PASS_WITH_NOTES | ok | ok | ok | a completed comparison is visible but not analyzed |
| case_597 | PASS | ok | ok | ok |  |
| case_598 | PASS | ok | ok | ok |  |
| case_599 | PASS | ok | ok | ok |  |
| case_600 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed |
| case_601 | PASS | ok | ok | ok |  |
| case_602 | PASS | ok | ok | ok |  |
| case_603 | PASS | ok | ok | ok |  |
| case_604 | PASS | ok | ok | ok |  |
| case_605 | PASS | ok | ok | ok |  |
| case_606 | PASS | ok | ok | ok |  |
| case_607 | PASS | ok | ok | ok |  |
| case_608 | PASS | ok | ok | ok |  |
| case_609 | PASS | ok | ok | ok |  |
| case_610 | PASS | ok | ok | ok |  |
| case_611 | PASS | ok | ok | ok |  |
| case_612 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_613 | PASS_WITH_NOTES | ok | ok | ok | a completed comparison is visible but not analyzed |
| case_614 | PASS | ok | ok | ok |  |
| case_617 | PASS | ok | ok | ok |  |
| case_618 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed |
| case_619 | PASS | ok | ok | ok |  |
| case_620 | PASS | ok | ok | ok |  |
| case_621 | PASS | ok | ok | ok |  |
| case_622 | PASS | ok | ok | ok |  |
| case_624 | PASS | ok | ok | ok |  |
| case_625 | PASS | ok | ok | ok |  |
| case_626 | PASS | ok | ok | ok |  |
| case_627 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed; a completed comparison is visible but not analyzed |
| case_628 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed |
| case_629 | PASS | ok | ok | ok |  |
| case_631 | PASS_WITH_NOTES | ok | ok | ok | request asks for a test but none is proposed |
| case_632 | PASS_WITH_NOTES | ok | ok | ok | a completed comparison is visible but not analyzed |
| case_634 | PASS | ok | ok | ok |  |
| case_635 | PASS | ok | ok | ok |  |
| case_638 | PASS_WITH_NOTES | ok | ok | ok | a completed comparison is visible but not analyzed |
| case_639 | PASS_WITH_NOTES | ok | ok | ok | a completed comparison is visible but not analyzed |
| case_640 | PASS_WITH_NOTES | ok | ok | ok | a completed comparison is visible but not analyzed |
| case_641 | PASS_WITH_NOTES | ok | ok | ok | a completed comparison is visible but not analyzed |
| case_642 | PASS_WITH_NOTES | ok | ok | ok | a completed comparison is visible but not analyzed |
| case_643 | PASS_WITH_NOTES | ok | ok | ok | a completed comparison is visible but not analyzed |
