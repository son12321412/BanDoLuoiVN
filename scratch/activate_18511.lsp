(defun _strip-M (h / ent ed txt)
  (setq ent (handent h))
  (if ent
    (progn
      (setq ed (entget ent))
      (setq txt (cdr (assoc 1 ed)))
      (if (and txt (or (= (substr txt 1 1) "M") (= (substr txt 1 1) "m")))
        (progn
          (entmod (subst (cons 1 (substr txt 2)) (assoc 1 ed) ed))
          (entupd ent)
        )
      )
    )
  )
)
(_strip-M "16AB")
(_strip-M "16AD")
(princ "\nSTRIPPED 16AB 16AD\n")
(princ)
