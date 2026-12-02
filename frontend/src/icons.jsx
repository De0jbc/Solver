import React from 'react';
const shapes={
 dashboard:<><rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/></>,
 map:<><path d="m3 5 6-2 6 2 6-2v16l-6 2-6-2-6 2Z"/><path d="M9 3v16m6-14v16"/></>,
 compare:<><rect x="3" y="4" width="7" height="16" rx="1.5"/><rect x="14" y="4" width="7" height="16" rx="1.5"/><path d="M6 9h1m-1 5h1m10-5h1m-1 5h1"/></>,
 bot:<><rect x="4" y="7" width="16" height="13" rx="3"/><path d="M12 3v4M2 12v4m20-4v4M8 16h8"/><circle cx="8" cy="12" r=".8"/><circle cx="16" cy="12" r=".8"/></>,
 flask:<><path d="M9 3h6m-5 0v7l-6 9a1.5 1.5 0 0 0 1.3 2h13.4a1.5 1.5 0 0 0 1.3-2l-6-9V3M7 15h10"/></>,
 cpu:<><rect x="6" y="6" width="12" height="12" rx="2"/><rect x="9" y="9" width="6" height="6" rx="1"/><path d="M9 2v4m6-4v4m-6 12v4m6-4v4M2 9h4m-4 6h4m12-6h4m-4 6h4"/></>,
 database:<><ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v7c0 1.7 3.6 3 8 3s8-1.3 8-3V5M4 12v7c0 1.7 3.6 3 8 3s8-1.3 8-3v-7"/></>,
 layers:<><path d="m12 3 10 5-10 5L2 8Zm-10 9 10 5 10-5M2 17l10 5 10-5"/></>,
 file:<><path d="M14 2H5v20h14V7Zm0 0v6h5M8 12h8m-8 4h8"/></>,
 arrow:<><path d="M4 12h16m-6-6 6 6-6 6"/></>,
 sun:<><circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5"/></>,
 moon:<path d="M20.5 13.2A8.8 8.8 0 0 1 10.8 3.5a9 9 0 1 0 9.7 9.7Z"/>,
 menu:<path d="M4 6h16M4 12h16M4 18h16"/>,close:<path d="m6 6 12 12M6 18 18 6"/>,
 activity:<path d="M2 12h5l3-8 4 16 3-8h5"/>,
 gauge:<><path d="M4 19a10 10 0 1 1 16 0M12 12l5-5"/><circle cx="12" cy="12" r="1.5"/><path d="M4 19h16"/></>,
 package:<><path d="m12 2 9 5v10l-9 5-9-5V7Zm-9 5 9 5 9-5m-9 5v10M7.5 4.5l9 5"/></>,
 factory:<><path d="M3 21V10l6 3V8l6 4V3h4l2 18ZM6 17h1m4 0h1m4 0h1"/></>,
 truck:<><path d="M2 5h12v12H2Zm12 5h4l4 4v3h-8"/><circle cx="6" cy="18" r="2"/><circle cx="18" cy="18" r="2"/></>,
 boxes:<><path d="m8 2 6 3v7l-6 3-6-3V5Zm-6 3 6 3 6-3m-6 3v7m7-5 7 3v7l-7 3-7-3v-5m7-5v7m-7-4 7 4 7-4m-7 4v6"/></>,
 euro:<><path d="M19 5a8 8 0 1 0 0 14M3 10h12M3 14h10"/></>,
 alert:<><path d="m12 3 10 18H2Z"/><path d="M12 9v5m0 3v.2"/></>,
 compass:<><circle cx="12" cy="12" r="10"/><path d="m16 8-3 5-5 3 3-5Z"/></>,
 refresh:<><path d="M20 8V3l-3 3a8 8 0 1 0 3 11M20 3h-5"/></>,
 play:<path d="m8 4 12 8-12 8Z"/>,save:<><path d="M3 3h15l3 3v15H3Zm4 0v7h10V3M7 21v-7h10v7"/></>,
 check:<path d="m5 12 4 4L19 6"/>,chevron:<path d="m9 5 7 7-7 7"/>,chevronDown:<path d="m5 9 7 7 7-7"/>,
 download:<><path d="M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5"/></>,search:<><circle cx="10" cy="10" r="6"/><path d="m15 15 6 6"/></>,
 user:<><circle cx="12" cy="7" r="4"/><path d="M4 22v-3a8 8 0 0 1 16 0v3"/></>,logout:<><path d="M9 3H3v18h6m0-9h13m-5-5 5 5-5 5"/></>
};
export function Icon({name='activity',size=20,strokeWidth=1.7,className='',...props}){return <svg xmlns="http://www.w3.org/2000/svg" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false" className={className} {...props}>{shapes[name]||shapes.activity}</svg>;}
export default Icon;
