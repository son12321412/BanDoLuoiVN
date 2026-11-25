(vl-load-com)

(defun _ent-bbox (obj / mn mx p1 p2)
  (vla-GetBoundingBox obj 'mn 'mx)
  (setq p1 (vlax-safearray->list mn))
  (setq p2 (vlax-safearray->list mx))
  (list (car p1) (cadr p1) (car p2) (cadr p2))
)

(defun _add-lwrect (ms x1 y1 x2 y2 w lay / arr pl)
  (setq arr (vlax-make-safearray vlax-vbDouble '(0 . 7)))
  (vlax-safearray-fill arr (list x1 y1 x2 y1 x2 y2 x1 y2))
  (setq pl (vla-AddLightWeightPolyline ms arr))
  (vla-put-Closed pl :vlax-true)
  (vla-put-ConstantWidth pl w)
  (vla-put-Layer pl lay)
  (vla-put-Color pl 256)
  pl
)

(defun _add-line (ms x1 y1 x2 y2 lay / p1 p2 ln)
  (setq p1 (vlax-3d-point x1 y1 0.0))
  (setq p2 (vlax-3d-point x2 y2 0.0))
  (setq ln (vla-AddLine ms p1 p2))
  (vla-put-Layer ln lay)
  (vla-put-Color ln 256)
  ln
)

(defun _set-text-pos (obj st h al x y)
  (vla-put-StyleName obj st)
  (vla-put-Height obj h)
  (vla-put-Color obj 256)
  (vla-put-Alignment obj al)
  (vla-put-TextAlignmentPoint obj (vlax-3d-point x y 0.0))
)

(defun _get-text-y (obj)
  (if (= (vla-get-Alignment obj) 0)
    (cadr (vlax-safearray->list (vlax-variant-value (vla-get-InsertionPoint obj))))
    (cadr (vlax-safearray->list (vlax-variant-value (vla-get-TextAlignmentPoint obj))))
  )
)

(defun _get-text-x (obj)
  (if (= (vla-get-Alignment obj) 0)
    (car (vlax-safearray->list (vlax-variant-value (vla-get-InsertionPoint obj))))
    (car (vlax-safearray->list (vlax-variant-value (vla-get-TextAlignmentPoint obj))))
  )
)

(defun c:UPDATE_STYLE_AND_TITLE (/ doc ms lays lay_dd frames del_objs td_texts
                                   bb w h fx0 fy0 ftx title_obj bullets
                                   left_lbls vals s tx ty)
  (setq doc (vla-get-ActiveDocument (vlax-get-acad-object)))
  (setq ms (vla-get-ModelSpace doc))
  (setq lays (vla-get-Layers doc))

  ;; 1. Change DAY_DAN layer color from 2 (Yellow) to 32 (Burnt Orange, RGB 165,82,0)
  (setq lay_dd (vl-catch-all-apply 'vla-Item (list lays "DAY_DAN")))
  (if (not (vl-catch-all-error-p lay_dd))
    (vla-put-Color lay_dd 32)
  )

  ;; 2. Change explicit yellow (color 2) -> ByLayer (on DAY_DAN) or 32; collect TIEU_DE frames & texts
  (setq frames '())
  (setq del_objs '())
  (setq td_texts '())

  (vlax-for obj ms
    (if (= (vla-get-Color obj) 2)
      (if (= (strcase (vla-get-Layer obj)) "DAY_DAN")
        (vla-put-Color obj 256)
        (vla-put-Color obj 32)
      )
    )
    (if (= (strcase (vla-get-Layer obj)) "TIEU_DE")
      (cond
        ((= (vla-get-ObjectName obj) "AcDbPolyline")
         (setq bb (_ent-bbox obj))
         (setq w (- (nth 2 bb) (nth 0 bb)))
         (setq h (- (nth 3 bb) (nth 1 bb)))
         (cond
           ((and (> w 1500.0) (< w 1620.0) (> h 1000.0) (< h 1105.0))
            (setq frames (cons (list (nth 0 bb) (nth 1 bb)) frames))
           )
           ((< w 1000.0)
            (setq del_objs (cons obj del_objs))
           )
         )
        )
        ((= (vla-get-ObjectName obj) "AcDbLine")
         (setq del_objs (cons obj del_objs))
        )
        ((= (vla-get-ObjectName obj) "AcDbText")
         (setq td_texts (cons obj td_texts))
        )
      )
    )
  )

  ;; Delete old small title/Pmax boxes & divider lines
  (foreach obj del_objs
    (vla-Delete obj)
  )

  ;; 3. Rebuild unified clean Title + Pmax/Loss frame & re-style texts for each sheet frame
  (foreach fr frames
    (setq fx0 (car fr))
    (setq fy0 (cadr fr))

    ;; Unified card frame (fx0+30, fy0+935) -> (fx0+740, fy0+1071)
    (_add-lwrect ms (+ fx0 30.0) (+ fy0 935.0) (+ fx0 740.0) (+ fy0 1071.0) 1.2 "TIEU_DE")
    ;; Header horizontal divider
    (_add-line ms (+ fx0 30.0) (+ fy0 1025.0) (+ fx0 740.0) (+ fy0 1025.0) "TIEU_DE")
    ;; Body vertical divider (Metadata | Power summary)
    (_add-line ms (+ fx0 390.0) (+ fy0 935.0) (+ fx0 390.0) (+ fy0 1025.0) "TIEU_DE")
    ;; Power summary row divider
    (_add-line ms (+ fx0 390.0) (+ fy0 980.0) (+ fx0 740.0) (+ fy0 980.0) "TIEU_DE")
    ;; Power summary label/value vertical divider
    (_add-line ms (+ fx0 575.0) (+ fy0 935.0) (+ fx0 575.0) (+ fy0 1025.0) "TIEU_DE")

    ;; Filter texts inside this drawing frame's top-left zone
    (setq ftx '())
    (foreach obj td_texts
      (setq tx (_get-text-x obj))
      (setq ty (_get-text-y obj))
      (if (and (>= tx fx0) (<= tx (+ fx0 900.0)) (>= ty (+ fy0 850.0)) (<= ty (+ fy0 1095.0)))
        (setq ftx (cons obj ftx))
      )
    )

    ;; Classify texts cleanly (idempotent)
    (setq title_obj nil)
    (setq bullets '())
    (setq left_lbls '())
    (setq vals '())

    (foreach obj ftx
      (setq s (vla-get-TextString obj))
      (setq ty (_get-text-y obj))
      (cond
        ((> ty (+ fy0 1025.0))
         (setq title_obj obj)
        )
        ((= (substr s 1 2) "- ")
         (setq bullets (cons obj bullets))
        )
        ((or (= (vla-get-Alignment obj) 11) (= s "$") (= s "!") (wcmatch s "*MW*"))
         (setq vals (cons obj vals))
        )
        (T
         (setq left_lbls (cons obj left_lbls))
        )
      )
    )

    ;; Sort each bucket top-to-bottom by Y
    (setq bullets (vl-sort bullets '(lambda (a b) (> (_get-text-y a) (_get-text-y b)))))
    (setq left_lbls (vl-sort left_lbls '(lambda (a b) (> (_get-text-y a) (_get-text-y b)))))
    (setq vals (vl-sort vals '(lambda (a b) (> (_get-text-y a) (_get-text-y b)))))

    ;; Apply clean placement and bold styling
    (if title_obj
      (_set-text-pos title_obj "VN_TIMES_BOLD" 14.0 10 (+ fx0 385.0) (+ fy0 1048.0))
    )
    (if (= (length bullets) 3)
      (progn
        (_set-text-pos (nth 0 bullets) "VN_BOLD" 8.5 9 (+ fx0 48.0) (+ fy0 1002.0))
        (_set-text-pos (nth 1 bullets) "VN_BOLD" 8.5 9 (+ fx0 48.0) (+ fy0 980.0))
        (_set-text-pos (nth 2 bullets) "VN_BOLD" 8.5 9 (+ fx0 48.0) (+ fy0 958.0))
      )
    )
    (if (= (length left_lbls) 2)
      (progn
        (_set-text-pos (nth 0 left_lbls) "VN_BOLD" 8.5 9 (+ fx0 408.0) (+ fy0 1002.5))
        (_set-text-pos (nth 1 left_lbls) "VN_BOLD" 8.5 9 (+ fx0 408.0) (+ fy0 957.5))
      )
    )
    (if (= (length vals) 2)
      (progn
        (_set-text-pos (nth 0 vals) "VN_BOLD" 9.5 11 (+ fx0 722.0) (+ fy0 1002.5))
        (_set-text-pos (nth 1 vals) "VN_BOLD" 9.5 11 (+ fx0 722.0) (+ fy0 957.5))
      )
    )
  )

  (vla-Regen doc acActiveViewport)
  (princ (strcat "\nUPDATED FRAMES: " (itoa (length frames)) "\n"))
  (princ)
)
