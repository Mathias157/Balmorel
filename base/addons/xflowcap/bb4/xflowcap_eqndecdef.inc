Equations
   QXFLOWCAP_S(Y,IRRRE,IRRRI,SSS)   'Electricity transmitted on a line in a season, at most a share of its capacity times the season length (MWh)'
;

* Energy, not power: within the season the line may run at its rated capacity in any time step (QXK_UP, VX_T.UP),
* as long as the season's total stays under the cap. A cap of 1 or more never binds.
QXFLOWCAP_S(IY411,IRE,IRI,IS3)$(XFLOWCAP_S(IRE,IRI,IS3) AND IXK_HASORPOT(IY411,IRE,IRI))..
    SUM(T, IHOURSINST(IS3,T)*VX_T(IY411,IRE,IRI,IS3,T))
    =L=
    XFLOWCAP_S(IRE,IRI,IS3)*SUM(T, IHOURSINST(IS3,T))*(
        XKFX(IY411,IRE,IRI)
      + VXKNACCUMNET(IY411,IRE,IRI)$SUM(Y$(YVALUE(Y) LE YVALUE(IY411)),IXKN(Y,IRE,IRI))
    );
