(vl-load-com)
(defun c:INSPECT_KQTT ( / acad doc ms f obj pts i n xs ys w h lay names)
  (setq acad (vlax-get-acad-object))
  (setq doc (vla-get-ActiveDocument acad))
  (setq ms (vla-get-ModelSpace doc))
  (setq f (open "c:/Users/haunt/Desktop/IE/Gemini CLI/scratch/kqtt_live_info.txt" "w"))

  (vlax-for obj ms
    (if (= (vla-get-ObjectName obj) "AcDbPolyline")
      (progn
        (setq pts (vlax-safearray->list (vlax-variant-value (vla-get-Coordinates obj))))
        (setq n (/ (length pts) 2))
        (if (>= n 4)
          (progn
            (setq xs nil ys nil i 0)
            (while (< i (length pts))
              (setq xs (cons (nth i pts) xs))
              (setq ys (cons (nth (1+ i) pts) ys))
              (setq i (+ i 2))
            )
            (setq w (- (apply 'max xs) (apply 'min xs))
                  h (- (apply 'max ys) (apply 'min ys)))
            (if (and (> w 1000.0) (> h 700.0))
              (write-line
                (strcat "FRAME|" (vla-get-Handle obj) "|" (vla-get-Layer obj) "|"
                        (rtos (apply 'min xs) 2 2) "|" (rtos (apply 'min ys) 2 2) "|"
                        (rtos (apply 'max xs) 2 2) "|" (rtos (apply 'max ys) 2 2) "|"
                        (rtos w 2 1) "x" (rtos h 2 1))
                f)
            )
          )
        )
      )
    )
  )

  (setq lay (vla-get-ActiveLayout doc))
  (vla-put-ConfigName lay "DWG To PDF.pc3")
  (setq names (vlax-safearray->list (vlax-variant-value (vla-GetCanonicalMediaNames lay))))
  (foreach nm names
    (if (vl-string-search "A3" nm)
      (write-line (strcat "MEDIA|" nm) f)
    )
  )
  (close f)
  (princ)
)
(c:INSPECT_KQTT)
