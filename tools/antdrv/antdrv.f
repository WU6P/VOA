      program antdrv
c     Unit driver: gains of one HFMUFES antenna exactly as ANTCALC loops.
c     stdin: kop  p(1..20)  offazim   -> stdout: ifreq ielev gain eff (hex)
      dimension parm(20),aex(4)
      COMMON /CON /D2R, DCL, GAMA, PI, PI2, PIO2, R2D, RO, VOFL
      read(*,*) kop, (parm(i),i=1,20), offazim
      D2R=.01745329251; PI=3.1415926; PI2=6.283185307; PIO2=1.570796326
      R2D=57.295779513; RO=6370.; VOFL=299.79246; GAMA=0.57721566
      call mufesint(kop,parm,asig,aeps,and,anl,anh,aex)
      do 40 ifreq=2,30
      freq=ifreq
      kas=0
      do 40 ielev=0,90
      delev=float(ielev)*.01745329
      call mufesgan(kop,kas+ielev,offazim,asig,aeps,and,anl,anh,
     +     aex,delev,freq,g,e)
40    write(*,'(2i4,2z17)') ifreq,ielev,g,e
      end
