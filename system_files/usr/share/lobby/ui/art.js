/* Six drawn scenes. The prototype uses them as its sample games. The real OS uses them as wallpaper for games without pictures.
   Each scene is 1600x900 with its subject near x=960. n is its dark colour, a its bright one. */
const grad=(id,a,b)=>`<linearGradient id="${id}" x2="0" y2="1"><stop stop-color="${a}"/><stop offset="1" stop-color="${b}"/></linearGradient>`;
const sky=id=>`<rect width="1600" height="900" fill="url(#${id})"/>`;
const pine=(x,y,s,c)=>`<path transform="translate(${x} ${y}) scale(${s})" fill="${c}" d="M0-210 32-140H18L56-76H34L80 0H-80L-34-76H-56L-18-140H-32Z"/>`;
const wood=(n,y,s,c,k)=>Array.from({length:n},(_,i)=>pine(i*1640/n+((i*k)%47)-20,y+((i*31)%40),s*(.8+((i*k)%7)/14),c)).join('')+`<path fill="${c}" d="M0 ${y-6}H1600V900H0Z"/>`;
const wave=(y,h,c)=>`<path fill="${c}" d="M-40 ${y}${Array.from({length:9},()=>`q50-${h} 100 0t100 0`).join('')}V900H-40Z"/>`;
const crystal=(x,y,s,r)=>`<g transform="translate(${x} ${y}) rotate(${r}) scale(${s})"><path fill="#58e6d3" d="M-30 0-38-120 0-190 34-120 30 0Z"/><path fill="#b9fff3" d="M-38-120 0-190-4-110-6 0H-30Z"/><path fill="#1f9c97" d="M34-120-4-110-6 0H30Z"/></g>`;

const SCENES=[
{id:'saltline',name:'Saltline',n:'#0a2c3a',a:'#ffd3b0',hours:42,pals:2,art:
 grad('a1','#e2607f','#ffd3b0')+grad('a2','#2b98a0','#0a3340')+sky('a1')+
 `<circle cx="1050" cy="310" r="185" fill="#fff0d6"/><path fill="#f7a59b" d="M180 210h260a34 34 0 0 0 0-68h-40a70 70 0 0 0-130 0h-90a34 34 0 0 0 0 68ZM1290 160h210a28 28 0 0 0 0-56h-30a56 56 0 0 0-104 0h-76a28 28 0 0 0 0 56Z"/>
 <path fill="#b5587f" d="M0 450V390Q140 300 280 372T560 412L660 452ZM1250 452Q1370 330 1470 356T1600 340V452Z"/><path fill="#8f3f6c" d="M0 450V420Q120 350 210 400T420 450ZM1420 452Q1500 380 1600 392V452Z"/>
 <rect y="446" width="1600" height="454" fill="url(#a2)"/><g fill="#ffe6c9"><rect x="900" y="462" width="320" height="8" rx="4"/><rect x="960" y="486" width="260" height="8" rx="4" opacity=".75"/><rect x="1010" y="512" width="150" height="8" rx="4" opacity=".55"/></g>
 <g transform="translate(940 500)"><path d="M-8-370h12V6H-8ZM-128-250h9V0h-9Z" fill="#4a1a34"/><path fill="#fff" d="M10-350Q170-250 150-50 80-76 10-56Z"/><path fill="#f3c9b8" d="M10-350Q100-240 72-66 40-68 10-56Z"/><path fill="#fff" d="M-16-330Q-104-200-110-46-60-66-16-54Z"/><path fill="#f3c9b8" d="M-134-236Q-196-150-206-40-168-54-134-46Z"/><path fill="#c92f4f" d="M4-370q44-16 78 6-36 6-78 26Z"/>
 <path fill="#5b1f3a" d="M-216-24Q-60 10 214-34 196 66 120 84H-130Q-190 60-216-24Z"/><path fill="#8d3350" d="M-216-24Q-60 10 214-34L208-8Q-60 34-206 4Z"/><g fill="#ffd3b0"><circle cx="-100" cy="42" r="9"/><circle cx="-40" cy="46" r="9"/><circle cx="20" cy="45" r="9"/><circle cx="80" cy="40" r="9"/></g></g>`+
 wave(566,22,'#1d7680')+wave(630,28,'#125463')+wave(716,34,'#0a2c3a')},
{id:'dust-kings',name:'Dust Kings',n:'#43131f',a:'#ffe07a',hours:118,pals:4,art:
 grad('b1','#3fb3c4','#ffe9b8')+grad('b2','#f0914a','#c4482f')+sky('b1')+
 `<circle cx="560" cy="200" r="74" fill="#fff7dc"/><path fill="#e8a06e" d="M0 470V330h90l26-60h190l30 90h120l20 110ZM1130 470l34-190h70l20-46h160l34 70h152v166Z"/>
 <path fill="#cf5f3d" d="M560 480l40-250h44l16-44h180l30 60h34l46 234Z"/><path fill="#a93f30" d="M760 186h80l30 60h34l46 234H800Z"/><path fill="#b8492f" d="M1300 490l30-120h270v120Z"/>
 <path fill="url(#b2)" d="M0 470Q360 400 760 468T1600 440V900H0Z"/><path fill="#a5342b" d="M0 610Q300 540 700 600T1600 560V900H0Z"/>
 <g fill="#ffd9a0"><circle cx="720" cy="512" r="62"/><circle cx="640" cy="500" r="78"/><circle cx="540" cy="520" r="60"/><circle cx="450" cy="530" r="42"/><circle cx="380" cy="545" r="26"/></g><g fill="#fff0cf"><circle cx="650" cy="480" r="46"/><circle cx="730" cy="500" r="36"/><circle cx="545" cy="504" r="34"/></g>
 <g transform="translate(960 520) rotate(-5)"><path fill="none" stroke="#2a0d18" stroke-width="13" stroke-linejoin="round" d="M-120-40-70-130H50L112-40"/><circle cx="-12" cy="-74" r="30" fill="#fff"/><path fill="#2a0d18" d="M-6-84h26v18H-6Z"/><path fill="#17a2b0" d="M-190-52h330l74 46-14 44h-380l-30-40Z"/><path fill="#0d6f80" d="M-210-6h422l-12 44h-380Z"/><path fill="#fff" d="M-40-52h70l-34 90h-70Z"/><path fill="#ffe07a" d="M184-24h26v20h-32Z"/><path fill="#e8432f" d="M-200-120h70l14 22h-84Z"/><path fill="#2a0d18" d="M-176-100h12v50h-12Z"/>
 <g fill="#2a0d18"><circle cx="-116" cy="44" r="58"/><circle cx="124" cy="44" r="58"/></g><g fill="#e9d9c4"><circle cx="-116" cy="44" r="25"/><circle cx="124" cy="44" r="25"/></g><g fill="#2a0d18"><circle cx="-116" cy="44" r="9"/><circle cx="124" cy="44" r="9"/></g></g>
 <path fill="#6d1d27" d="M0 690Q420 610 860 680T1600 650V900H0Z"/><path fill="#43131f" d="M0 780Q500 710 980 770T1600 750V900H0Z"/>`},
{id:'hollow-pines',name:'Hollow Pines',n:'#0f241f',a:'#ffcf6b',hours:9,pals:0,art:
 grad('c1','#6fa79b','#dfeccb')+sky('c1')+`<circle cx="1180" cy="190" r="84" fill="#f8fbe6"/><path fill="#8fbcab" d="M0 470 240 250 420 380 660 190 900 400 1130 280 1380 430 1600 300V900H0Z"/>`+
 wood(26,430,.62,'#6b9d8c',17)+wood(19,505,.95,'#3d6f62',23)+
 `<g transform="translate(960 560)"><path fill="#eef3da" opacity=".7" d="M74-190q-26-34 4-62t-6-70q50 34 26 74t2 58Z"/><path fill="#2a1a17" d="M62-196h40v90H62Z"/><path fill="#5a3226" d="M-130-90H130V20H-130Z"/><path fill="#43231c" d="M-130-66H130v8H-130ZM-130-36H130v8H-130ZM-130-6H130v8H-130Z"/><path fill="#22312b" d="M-166-82 0-198 166-82Z"/><path fill="#35493f" d="M-166-82 0-198 20-184-122-82Z"/><path fill="#ffcf6b" d="M-92-56h62v46h-62ZM54-56h46v46H54Z"/><path fill="#5a3226" d="M-64-56h6v46h-6ZM-92-36h62v6h-62ZM74-56h6v46h-6Z"/><path fill="#22100d" d="M-10-60h46v80h-46Z"/></g>
 <path fill="#ffe3a0" opacity=".45" d="M868 570h62l40 60H830Z"/>`+
 `<g>${pine(520,610,1.55,'#1d4038')}${pine(1290,600,1.4,'#1d4038')}${pine(700,640,1.1,'#1d4038')}<path fill="#1d4038" d="M0 606Q700 570 1600 600V900H0Z"/></g><g>${pine(250,690,2.700,'#0f241f')}${pine(1420,700,2.900,'#0f241f')}</g><path fill="#0f241f" d="M0 690Q400 650 800 690T1600 670V900H0Z"/>`},
{id:'moonyard',name:'Moonyard',n:'#101c24',a:'#ff9d7a',hours:63,pals:1,art:
 grad('d1','#0b171f','#2d6370')+sky('d1')+`<g fill="#fff">${Array.from({length:70},(_,i)=>`<circle cx="${(i*271)%1600}" cy="${(i*137)%470}" r="${1+(i%4)*.8}" opacity="${.4+(i%5)*.13}"/>`).join('')}</g>
 <clipPath id="dc"><circle cx="1090" cy="250" r="190"/></clipPath><path fill="none" stroke="#ffd9bd" stroke-width="16" stroke-linecap="round" d="M800 330A330 70-14 0 1 1390 160" opacity=".8"/>
 <g clip-path="url(#dc)"><rect x="880" y="40" width="420" height="420" fill="#ff8a68"/><path fill="#ffb693" d="M880 110q210 70 420-20v56q-210 80-420 24Z"/><path fill="#f06a55" d="M880 250q210 60 420-30v70q-210 80-420 34Z"/><path fill="#ffcdb0" d="M880 356q210 50 420-24v26q-210 70-420 34Z"/><path fill="#7d2b3c" opacity=".55" d="M1190 40q150 210-90 420h220V40Z"/></g>
 <path fill="none" stroke="#fff0e2" stroke-width="18" stroke-linecap="round" d="M800 330A330 70-14 0 0 1390 160"/>
 <path fill="#6d8590" d="M0 540Q220 480 460 524T920 510 1600 500V900H0Z"/><g fill="#4f6570"><ellipse cx="330" cy="580" rx="110" ry="20"/><ellipse cx="1330" cy="560" rx="130" ry="22"/><ellipse cx="660" cy="620" rx="70" ry="13"/></g>
 <g transform="translate(860 540)"><path fill="#33454f" d="M-150 44H190v14H-150Z" opacity=".6"/><path fill="none" stroke="#d6dee2" stroke-width="11" stroke-linecap="round" d="M-62-34-118 44M62-34l56 78M-142 44h48M94 44h48"/><path fill="#e8eef0" d="M-80-110H80L92-34H-92Z"/><path fill="#aebcc3" d="M20-110H80L92-34H26Z"/><path fill="#ff8a68" d="M-84-84H84l3 18H-87Z"/><path fill="#e8eef0" d="M-52-110q0-84 52-84t52 84Z"/><path fill="#1d3d49" d="M-30-126q0-38 30-38t30 38Z"/><path fill="#8fe0e4" d="M-22-130q2-24 20-26l-8 26Z"/><path fill="#d6dee2" d="M36-184h7v-56h-7Z"/><circle cx="40" cy="-244" r="10" fill="#ff5d4a"/></g>
 <path fill="#33454f" d="M0 640Q360 590 760 640T1600 610V900H0Z"/><path fill="#101c24" d="M0 740Q460 680 900 734T1600 712V900H0Z"/>`},
{id:'paper-knights',name:'Paper Knights',n:'#1b2358',a:'#ffcf3d',hours:27,pals:3,art:
 grad('e1','#ffc42e','#ffe07d')+sky('e1')+`<g fill="#ffdb66">${Array.from({length:12},(_,i)=>`<path transform="rotate(${i*30} 960 420)" d="M960 420 900-700h120Z"/>`).join('')}</g>
 <g fill="#fff"><path d="M210 230h230l-30-46-46 14-34-56-54 34-28-18Z"/><path d="M1270 170h220l-34-40-38 8-40-48-48 36-28-10Z"/></g>
 <path fill="#f4614a" d="M0 520 260 360 520 500 760 420 1200 440 1600 350V900H0Z"/><path fill="#d2402f" d="M260 360 520 500 330 560ZM1200 440 1600 350V520Z"/>
 <g transform="translate(960 520)"><path fill="#fff" d="M-190-150H190V40H-190Z"/><path fill="#d9def5" d="M60-150H190V40H60Z"/><path fill="#fff" d="M-190-150v-24h36v24h36v-24h36v24h36v-24h36v24h36v-24h36v24h36v-24h36v24h38v-24h36v24Z"/><path fill="#fff" d="M-250-230h100V40h-100ZM150-230h100V40H150Z"/><path fill="#d9def5" d="M-184-230h34V40h-34ZM216-230h34V40h-34Z"/><path fill="#fff" d="M-62-300H62v150H-62Z"/><path fill="#d9def5" d="M20-300H62v150H20Z"/>
 <path fill="#2f56c8" d="M-268-230-200-340-132-230ZM132-230 200-340 268-230ZM-82-300 0-420 82-300Z"/><path fill="#1f3c99" d="M-200-340-132-230H-184ZM200-340 268-230H216ZM0-420 82-300H20Z"/>
 <path fill="#1b2358" d="M-4-480h8v64h-8ZM-204-396h8v60h-8ZM196-396h8v60h-8Z"/><path fill="#e5382b" d="M4-480 74-460 4-438ZM-196-396l56 16-56 18ZM204-396l56 16-56 18Z"/><path fill="#1b2358" d="M-44 40v-90q0-44 44-44T44-50v90ZM-212-180h24v40h-24ZM188-180h24v40h-24ZM-12-250h24v44h-24Z"/></g>
 <path fill="#fff" d="M0 600 300 520 640 590 960 540 1300 590 1600 520V900H0Z"/><path fill="#2f56c8" d="M0 670 380 590 800 660 1180 600 1600 660V900H0Z"/><path fill="#1b2358" d="M0 760 460 690 900 750 1320 694 1600 740V900H0Z"/>`},
{id:'deepshift',name:'Deepshift',n:'#22091c',a:'#58e6d3',hours:3,pals:0,art:
 grad('f1','#5a1438','#e2566a')+sky('f1')+`<path fill="#a92a55" d="M0 0H1600V300L1500 200 1400 340 1290 180 1160 250 1040 130 900 210 780 120 660 260 520 170 400 330 250 190 120 320 0 240Z"/><path fill="#a92a55" d="M0 560 200 470 420 540 700 490 1000 520 1300 470 1600 540V900H0Z"/>`+
 crystal(620,560,1.150,-14)+crystal(700,570,.75,12)+crystal(1290,560,1.400,10)+crystal(1200,570,.8,-16)+crystal(1390,580,.8,26)+
 `<path fill="#6a1740" d="M0 0H1600V190L1510 90 1390 230 1270 70 1080 120 940 40 760 90 600 40 470 220 330 80 170 260 0 120Z"/>
 <g transform="translate(950 540)"><path fill="#ffb84d" d="M-120-120H60q34 0 34 34V0H-120Z"/><path fill="#e08a2c" d="M-120-40H94V0H-120Z"/><path fill="#2f0d26" d="M-20-104H52q24 0 24 24v26H-20Z"/><path fill="#8ff4e6" d="M-8-94H20L0-60H-8Z"/><path fill="#c9ced8" d="M94-84 210-34 94 0Z"/><path fill="#8b8fa3" d="M118-74v66l22-9v-47ZM160-56v32l20-8v-16Z"/><path fill="#2f0d26" d="M-140-4H100q30 0 30 30t-30 30H-140q-30 0-30-30t30-30Z"/><g fill="#c9ced8"><circle cx="-134" cy="26" r="17"/><circle cx="-76" cy="26" r="17"/><circle cx="-18" cy="26" r="17"/><circle cx="40" cy="26" r="17"/><circle cx="96" cy="26" r="17"/></g><path fill="#2f0d26" d="M-96-176h18v58h-18Z"/><circle cx="-60" cy="-144" r="13" fill="#fff3c4"/></g>
 <path fill="#6a1740" d="M0 640 300 580 640 610 1000 590 1330 610 1600 570V900H0Z"/><path fill="#22091c" d="M0 740 340 690 700 730 1100 690 1600 720V900H0Z"/>`}
];
