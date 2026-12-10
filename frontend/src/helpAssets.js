/* First-party Help assets work at / and GitHub Pages base paths. */
export function prepareHelpAssets(){
 const base=import.meta.env.BASE_URL||'/';
 const applicationBase=new URL(base.endsWith('/')?base:base+'/',window.location.origin);
 const assetBase=new URL('help/',applicationBase).href;
 window.SUPPLY_SOLVER_HELP_BASE=assetBase;
 return assetBase;
}
