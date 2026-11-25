(defun _repl-box (h lyr x1 y1 x2 y2 / ent)
  (setq ent (handent h))
  (if ent (entdel ent))
  (entmake (list '(0 . "LWPOLYLINE") '(100 . "AcDbEntity") (cons 8 lyr)
                 '(100 . "AcDbPolyline") '(90 . 4) '(70 . 1) '(43 . 0.0)
                 (list 10 x1 y1) (list 10 x2 y1) (list 10 x2 y2) (list 10 x1 y2)))
)

(defun _mov-txt (h ha va x y / ent ed)
  (setq ent (handent h))
  (if ent
    (progn
      (setq ed (entget ent))
      (setq ed (subst (cons 72 ha) (assoc 72 ed) ed))
      (setq ed (subst (cons 73 va) (assoc 73 ed) ed))
      (setq ed (subst (list 10 x y 0.0) (assoc 10 ed) ed))
      (if (assoc 11 ed)
        (setq ed (subst (list 11 x y 0.0) (assoc 11 ed) ed))
        (setq ed (append ed (list (list 11 x y 0.0))))
      )
      (entmod ed)
      (entupd ent)
    )
  )
)

(defun c:FIT_FRAME_AND_TITLE ( / )
  ;; Outer border: uniform ~30mm margin around all Left content [90..1639.6, 121.2..1166]
  (_repl-box "620" "TIEU_DE" 60.0 95.0 1670.0 1190.0)

  ;; Top-left Header Box (left edge aligned at x=90.0, bottom clear at y=964.0 > wire 950.8)
  (_repl-box "653" "TIEU_DE" 90.0 1034.0 800.0 1166.0)
  (_repl-box "654" "TIEU_DE" 90.0 964.0 490.0 1034.0)

  ;; Texts inside 653 & 654
  (_mov-txt "40" 1 2 445.0 1140.0)
  (_mov-txt "41" 0 2 116.0 1106.0)
  (_mov-txt "42" 0 2 116.0 1080.0)
  (_mov-txt "43" 0 2 116.0 1054.0)
  (_mov-txt "44" 0 2 116.0 1012.0)
  (_mov-txt "45" 1 2 455.0 1012.0)
  (_mov-txt "46" 0 2 116.0 984.0)
  (_mov-txt "47" 1 2 455.0 984.0)

  (princ "\nFIT_FRAME_AND_TITLE DONE\n")
  (princ)
)
(c:FIT_FRAME_AND_TITLE)
