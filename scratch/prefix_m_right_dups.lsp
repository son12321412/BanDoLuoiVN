(defun _prefix-m (h / ent ed txt)
  (setq ent (handent h))
  (if ent
    (progn
      (setq ed (entget ent))
      (setq txt (cdr (assoc 1 ed)))
      (if (and txt (/= (substr txt 1 1) "m") (/= (substr txt 1 1) "M"))
        (progn
          (entmod (subst (cons 1 (strcat "m" txt)) (assoc 1 ed) ed))
          (entupd ent)
        )
      )
    )
  )
)

(defun c:PREFIX_M_BTB ( / )
  ;; Bus (@ -> m@)
  (_prefix-m "1431") ; @36202/220/NghiSon
  (_prefix-m "FA4")  ; @36203/220/TD.BimSon
  (_prefix-m "FFD")  ; @36206/220/NongCong
  (_prefix-m "F99")  ; @36208/220/TD.HuaNa
  (_prefix-m "142D") ; @36210/220/ThanhHoa
  (_prefix-m "F93")  ; @36218/220/TD.DongVan
  (_prefix-m "10AC") ; @37203/220/MT.QuynhLuu
  (_prefix-m "1436") ; @37204/220/NamCam
  (_prefix-m "10B9") ; @37215/220/TD.QuyHop
  (_prefix-m "108B") ; @37501/500/QuynhLuu
  (_prefix-m "1450") ; @38201/220/HaTinh

  ;; Duong day & MBA (# -> m#)
  (_prefix-m "13C4") ; #36208-36218/9/300/1
  (_prefix-m "1409") ; #37204-37201/40/660/2
  (_prefix-m "17C1") ; #37204-37202/55/660/1
  (_prefix-m "13FC") ; #37204-37203/50/400/2
  (_prefix-m "13F4") ; #37205-37215/62/660/2
  (_prefix-m "1449") ; #37209-37202/85/660/1
  (_prefix-m "108A") ; #37501-37205/900/0.5/2

  ;; Nguon (& -> m&)
  (_prefix-m "F9D")  ; &36208/120+30
  (_prefix-m "F97")  ; &36218/42+10
  (_prefix-m "1730") ; &37203/160+40
  (_prefix-m "1736") ; &37215/345+130

  (princ "\nPREFIX_M_BTB DONE\n")
  (princ)
)
(c:PREFIX_M_BTB)
