import{B as e,C as t,E as n,K as r,L as i,N as a,P as o,X as s,_ as c,b as l,q as u,w as d,y as f,z as p}from"./index-BbB3WiCu.js";import{a as m,o as h,r as g}from"./ramps-DKxom8_L.js";import{a as _,c as v,i as y,n as b,o as x,r as ee,s as te,t as ne}from"./geo-BEq-VxfZ.js";import{A as S,B as re,C as ie,E as ae,F as oe,H as C,I as w,J as T,K as se,L as ce,O as le,P as ue,S as E,T as de,U as fe,V as pe,X as D,Y as O,Z as me,a as he,b as k,f as A,h as j,i as M,j as ge,k as _e,l as ve,m as N,n as P,o as F,q as I,r as ye,s as be,t as L,v as R,w as xe,y as Se}from"./three.module-C7kgltsi.js";var Ce=new M,z=new O,we=class extends Se{constructor(){super(),this.isLineSegmentsGeometry=!0,this.type=`LineSegmentsGeometry`,this.setIndex([0,2,1,2,3,1,2,4,3,4,5,3,4,6,5,6,7,5]),this.setAttribute(`position`,new N([-1,2,0,1,2,0,-1,1,0,1,1,0,-1,0,0,1,0,0,-1,-1,0,1,-1,0],3)),this.setAttribute(`uv`,new N([-1,2,1,2,-1,1,1,1,-1,-1,1,-1,-1,-2,1,-2],2))}applyMatrix4(e){let t=this.attributes.instanceStart,n=this.attributes.instanceEnd;return t!==void 0&&(t.applyMatrix4(e),n.applyMatrix4(e),t.needsUpdate=!0),this.boundingBox!==null&&this.computeBoundingBox(),this.boundingSphere!==null&&this.computeBoundingSphere(),this}setPositions(e){let t;e instanceof Float32Array?t=e:Array.isArray(e)&&(t=new Float32Array(e));let n=new k(t,6,1);return this.setAttribute(`instanceStart`,new E(n,3,0)),this.setAttribute(`instanceEnd`,new E(n,3,3)),this.instanceCount=this.attributes.instanceStart.count,this.computeBoundingBox(),this.computeBoundingSphere(),this}setColors(e){let t;e instanceof Float32Array?t=e:Array.isArray(e)&&(t=new Float32Array(e));let n=new k(t,6,1);return this.setAttribute(`instanceColorStart`,new E(n,3,0)),this.setAttribute(`instanceColorEnd`,new E(n,3,3)),this}fromWireframeGeometry(e){return this.setPositions(e.attributes.position.array),this}fromEdgesGeometry(e){return this.setPositions(e.attributes.position.array),this}fromMesh(e){return this.fromWireframeGeometry(new me(e.geometry)),this}fromLineSegments(e){let t=e.geometry;return this.setPositions(t.attributes.position.array),this}computeBoundingBox(){this.boundingBox===null&&(this.boundingBox=new M);let e=this.attributes.instanceStart,t=this.attributes.instanceEnd;e!==void 0&&t!==void 0&&(this.boundingBox.setFromBufferAttribute(e),Ce.setFromBufferAttribute(t),this.boundingBox.union(Ce))}computeBoundingSphere(){this.boundingSphere===null&&(this.boundingSphere=new fe),this.boundingBox===null&&this.computeBoundingBox();let e=this.attributes.instanceStart,t=this.attributes.instanceEnd;if(e!==void 0&&t!==void 0){let n=this.boundingSphere.center;this.boundingBox.getCenter(n);let r=0;for(let i=0,a=e.count;i<a;i++)z.fromBufferAttribute(e,i),r=Math.max(r,n.distanceToSquared(z)),z.fromBufferAttribute(t,i),r=Math.max(r,n.distanceToSquared(z));this.boundingSphere.radius=Math.sqrt(r),isNaN(this.boundingSphere.radius)&&console.error(`THREE.LineSegmentsGeometry.computeBoundingSphere(): Computed radius is NaN. The instanced position data is likely to have NaN values.`,this)}}toJSON(){}};P.line={worldUnits:{value:1},linewidth:{value:1},resolution:{value:new T},dashOffset:{value:0},dashScale:{value:1},dashSize:{value:1},gapSize:{value:1}},L.line={uniforms:I.merge([P.common,P.fog,P.line]),vertexShader:`
		#include <common>
		#include <color_pars_vertex>
		#include <fog_pars_vertex>
		#include <logdepthbuf_pars_vertex>
		#include <clipping_planes_pars_vertex>

		uniform float linewidth;
		uniform vec2 resolution;

		attribute vec3 instanceStart;
		attribute vec3 instanceEnd;

		attribute vec3 instanceColorStart;
		attribute vec3 instanceColorEnd;

		#ifdef WORLD_UNITS

			varying vec4 worldPos;
			varying vec3 worldStart;
			varying vec3 worldEnd;

			#ifdef USE_DASH

				varying vec2 vUv;

			#endif

		#else

			varying vec2 vUv;

		#endif

		#ifdef USE_DASH

			uniform float dashScale;
			attribute float instanceDistanceStart;
			attribute float instanceDistanceEnd;
			varying float vLineDistance;

		#endif

		float trimSegmentAlpha( const in vec4 start, const in vec4 end ) {

			// compute the interpolation factor needed to trim the segment so it terminates
			// between the camera plane and the near plane

			// conservative estimate of the near plane
			float a = projectionMatrix[ 2 ][ 2 ]; // 3nd entry in 3th column
			float b = projectionMatrix[ 3 ][ 2 ]; // 3nd entry in 4th column

			// we need different nearEstimate formula for reversed and default depth buffer
			// a is positive with a reversed depth buffer so it can be used for controlling the code flow
			float nearEstimate = ( a > 0.0 ) ? ( - b / ( a + 1.0 ) ) : ( - 0.5 * b / a );

			return ( nearEstimate - start.z ) / ( end.z - start.z );

		}

		void main() {

			#ifdef USE_COLOR

				vColor.xyz = ( position.y < 0.5 ) ? instanceColorStart : instanceColorEnd;

			#endif

			float aspect = resolution.x / resolution.y;

			// camera space
			vec4 start = modelViewMatrix * vec4( instanceStart, 1.0 );
			vec4 end = modelViewMatrix * vec4( instanceEnd, 1.0 );

			#ifdef USE_DASH

				float lineDistanceStart = dashScale * instanceDistanceStart;
				float lineDistanceEnd = dashScale * instanceDistanceEnd;

			#endif

			#ifdef WORLD_UNITS

				worldStart = start.xyz;
				worldEnd = end.xyz;

			#else

				vUv = uv;

			#endif

			// special case for perspective projection, and segments that terminate either in, or behind, the camera plane
			// clearly the gpu firmware has a way of addressing this issue when projecting into ndc space
			// but we need to perform ndc-space calculations in the shader, so we must address this issue directly
			// perhaps there is a more elegant solution -- WestLangley

			bool perspective = ( projectionMatrix[ 2 ][ 3 ] == - 1.0 ); // 4th entry in the 3rd column

			if ( perspective ) {

				if ( start.z < 0.0 && end.z >= 0.0 ) {

					float alpha = trimSegmentAlpha( start, end );
					end.xyz = mix( start.xyz, end.xyz, alpha );

					#ifdef USE_DASH

						lineDistanceEnd = mix( lineDistanceStart, lineDistanceEnd, alpha );

					#endif

				} else if ( end.z < 0.0 && start.z >= 0.0 ) {

					float alpha = trimSegmentAlpha( end, start );
					start.xyz = mix( end.xyz, start.xyz, alpha );

					#ifdef USE_DASH

						lineDistanceStart = mix( lineDistanceEnd, lineDistanceStart, alpha );

					#endif

				}

			}

			#ifdef USE_DASH

				vLineDistance = ( position.y < 0.5 ) ? lineDistanceStart : lineDistanceEnd;
				vUv = uv;

			#endif

			// clip space
			vec4 clipStart = projectionMatrix * start;
			vec4 clipEnd = projectionMatrix * end;

			// ndc space
			vec3 ndcStart = clipStart.xyz / clipStart.w;
			vec3 ndcEnd = clipEnd.xyz / clipEnd.w;

			// direction
			vec2 dir = ndcEnd.xy - ndcStart.xy;

			// account for clip-space aspect ratio
			dir.x *= aspect;
			dir = normalize( dir );

			#ifdef WORLD_UNITS

				vec3 worldDir = normalize( end.xyz - start.xyz );
				vec3 tmpFwd = perspective ? normalize( mix( start.xyz, end.xyz, 0.5 ) ) : vec3( 0.0, 0.0, - 1.0 );
				vec3 worldUp = normalize( cross( worldDir, tmpFwd ) );
				vec3 worldFwd = cross( worldDir, worldUp );
				worldPos = position.y < 0.5 ? start: end;

				// height offset
				float hw = linewidth * 0.5;
				worldPos.xyz += position.x < 0.0 ? hw * worldUp : - hw * worldUp;

				// don't extend the line if we're rendering dashes because we
				// won't be rendering the endcaps
				#ifndef USE_DASH

					// cap extension
					worldPos.xyz += position.y < 0.5 ? - hw * worldDir : hw * worldDir;

					// add width to the box
					worldPos.xyz += worldFwd * hw;

					// endcaps
					if ( position.y > 1.0 || position.y < 0.0 ) {

						worldPos.xyz -= worldFwd * 2.0 * hw;

					}

				#endif

				// project the worldpos
				vec4 clip = projectionMatrix * worldPos;

				// shift the depth of the projected points so the line
				// segments overlap neatly
				vec3 clipPose = ( position.y < 0.5 ) ? ndcStart : ndcEnd;

				// only shift the depth of vertices in front of the camera (#35137)
				if ( clip.w > 0.0 ) clip.z = clipPose.z * clip.w;

			#else

				vec2 offset = vec2( dir.y, - dir.x );
				// undo aspect ratio adjustment
				dir.x /= aspect;
				offset.x /= aspect;

				// sign flip
				if ( position.x < 0.0 ) offset *= - 1.0;

				// endcaps
				if ( position.y < 0.0 ) {

					offset += - dir;

				} else if ( position.y > 1.0 ) {

					offset += dir;

				}

				// adjust for linewidth
				offset *= linewidth;

				// adjust for clip-space to screen-space conversion // maybe resolution should be based on viewport ...
				offset /= resolution.y;

				// select end
				vec4 clip = ( position.y < 0.5 ) ? clipStart : clipEnd;

				// back to clip space
				offset *= clip.w;

				clip.xy += offset;

			#endif

			gl_Position = clip;

			vec4 mvPosition = ( position.y < 0.5 ) ? start : end; // this is an approximation

			#include <logdepthbuf_vertex>
			#include <clipping_planes_vertex>
			#include <fog_vertex>

		}
		`,fragmentShader:`
		uniform vec3 diffuse;
		uniform float opacity;
		uniform float linewidth;

		#ifdef USE_DASH

			uniform float dashOffset;
			uniform float dashSize;
			uniform float gapSize;

		#endif

		varying float vLineDistance;

		#ifdef WORLD_UNITS

			varying vec4 worldPos;
			varying vec3 worldStart;
			varying vec3 worldEnd;

			#ifdef USE_DASH

				varying vec2 vUv;

			#endif

		#else

			varying vec2 vUv;

		#endif

		#include <common>
		#include <color_pars_fragment>
		#include <fog_pars_fragment>
		#include <logdepthbuf_pars_fragment>
		#include <clipping_planes_pars_fragment>

		vec2 closestLineToLine(vec3 p1, vec3 p2, vec3 p3, vec3 p4) {

			float mua;
			float mub;

			vec3 p13 = p1 - p3;
			vec3 p43 = p4 - p3;

			vec3 p21 = p2 - p1;

			float d1343 = dot( p13, p43 );
			float d4321 = dot( p43, p21 );
			float d1321 = dot( p13, p21 );
			float d4343 = dot( p43, p43 );
			float d2121 = dot( p21, p21 );

			float denom = d2121 * d4343 - d4321 * d4321;

			float numer = d1343 * d4321 - d1321 * d4343;

			mua = numer / denom;
			mua = clamp( mua, 0.0, 1.0 );
			mub = ( d1343 + d4321 * ( mua ) ) / d4343;
			mub = clamp( mub, 0.0, 1.0 );

			return vec2( mua, mub );

		}

		void main() {

			float alpha = opacity;
			vec4 diffuseColor = vec4( diffuse, alpha );

			#include <clipping_planes_fragment>

			#ifdef USE_DASH

				if ( vUv.y < - 1.0 || vUv.y > 1.0 ) discard; // discard endcaps

				if ( mod( vLineDistance + dashOffset, dashSize + gapSize ) > dashSize ) discard; // todo - FIX

			#endif

			#ifdef WORLD_UNITS

				float len;

				if ( isOrthographic ) {

					// View rays are parallel to the z axis so the distance reduces to camera-space XY
					vec2 lineDir = worldEnd.xy - worldStart.xy;
					float t = clamp( dot( worldPos.xy - worldStart.xy, lineDir ) / dot( lineDir, lineDir ), 0.0, 1.0 );
					len = length( worldStart.xy + lineDir * t - worldPos.xy );

				} else {

					// Find the closest points on the view ray and the line segment
					vec3 rayEnd = normalize( worldPos.xyz ) * 1e5;
					vec3 lineDir = worldEnd - worldStart;
					vec2 params = closestLineToLine( worldStart, worldEnd, vec3( 0.0, 0.0, 0.0 ), rayEnd );

					vec3 p1 = worldStart + lineDir * params.x;
					vec3 p2 = rayEnd * params.y;
					vec3 delta = p1 - p2;
					len = length( delta );

				}

				float norm = len / linewidth;

				#ifndef USE_DASH

					#ifdef USE_ALPHA_TO_COVERAGE

						float dnorm = fwidth( norm );
						alpha = 1.0 - smoothstep( 0.5 - dnorm, 0.5 + dnorm, norm );

					#else

						if ( norm > 0.5 ) {

							discard;

						}

					#endif

				#endif

			#else

				#ifdef USE_ALPHA_TO_COVERAGE

					// artifacts appear on some hardware if a derivative is taken within a conditional
					float a = vUv.x;
					float b = ( vUv.y > 0.0 ) ? vUv.y - 1.0 : vUv.y + 1.0;
					float len2 = a * a + b * b;
					float dlen = fwidth( len2 );

					if ( abs( vUv.y ) > 1.0 ) {

						alpha = 1.0 - smoothstep( 1.0 - dlen, 1.0 + dlen, len2 );

					}

				#else

					if ( abs( vUv.y ) > 1.0 ) {

						float a = vUv.x;
						float b = ( vUv.y > 0.0 ) ? vUv.y - 1.0 : vUv.y + 1.0;
						float len2 = a * a + b * b;

						if ( len2 > 1.0 ) discard;

					}

				#endif

			#endif

			#include <logdepthbuf_fragment>
			#include <color_fragment>

			gl_FragColor = vec4( diffuseColor.rgb, alpha );

			#include <tonemapping_fragment>
			#include <colorspace_fragment>
			#include <fog_fragment>
			#include <premultiplied_alpha_fragment>

		}
		`};var Te=class extends C{constructor(e){super({type:`LineMaterial`,uniforms:I.clone(L.line.uniforms),vertexShader:L.line.vertexShader,fragmentShader:L.line.fragmentShader,clipping:!0}),this.isLineMaterial=!0,this.setValues(e)}get color(){return this.uniforms.diffuse.value}set color(e){this.uniforms.diffuse.value=e}get worldUnits(){return`WORLD_UNITS`in this.defines}set worldUnits(e){e===!0!==this.worldUnits&&(this.needsUpdate=!0),e===!0?this.defines.WORLD_UNITS=``:delete this.defines.WORLD_UNITS}get linewidth(){return this.uniforms.linewidth.value}set linewidth(e){this.uniforms.linewidth&&(this.uniforms.linewidth.value=e)}get dashed(){return`USE_DASH`in this.defines}set dashed(e){e===!0!==this.dashed&&(this.needsUpdate=!0),e===!0?this.defines.USE_DASH=``:delete this.defines.USE_DASH}get dashScale(){return this.uniforms.dashScale.value}set dashScale(e){this.uniforms.dashScale.value=e}get dashSize(){return this.uniforms.dashSize.value}set dashSize(e){this.uniforms.dashSize.value=e}get dashOffset(){return this.uniforms.dashOffset.value}set dashOffset(e){this.uniforms.dashOffset.value=e}get gapSize(){return this.uniforms.gapSize.value}set gapSize(e){this.uniforms.gapSize.value=e}get opacity(){return this.uniforms.opacity.value}set opacity(e){this.uniforms&&(this.uniforms.opacity.value=e)}get resolution(){return this.uniforms.resolution.value}set resolution(e){this.uniforms.resolution.value.copy(e)}get alphaToCoverage(){return`USE_ALPHA_TO_COVERAGE`in this.defines}set alphaToCoverage(e){this.defines&&(e===!0!==this.alphaToCoverage&&(this.needsUpdate=!0),e===!0?this.defines.USE_ALPHA_TO_COVERAGE=``:delete this.defines.USE_ALPHA_TO_COVERAGE)}},B=new D,Ee=new O,De=new O,V=new D,H=new D,U=new D,W=new O,G=new _e,K=new ie,Oe=new O,q=new M,J=new fe,Y=new D,X,Z;function ke(e,t,n){return Y.set(0,0,-t,1).applyMatrix4(e.projectionMatrix),Y.multiplyScalar(1/Y.w),Y.x=Z/n.width,Y.y=Z/n.height,Y.applyMatrix4(e.projectionMatrixInverse),Y.multiplyScalar(1/Y.w),Math.abs(Math.max(Y.x,Y.y))}function Ae(e,t){let n=e.matrixWorld,r=e.geometry,i=r.attributes.instanceStart,a=r.attributes.instanceEnd,o=Math.min(r.instanceCount,i.count);for(let r=0,s=o;r<s;r++){K.start.fromBufferAttribute(i,r),K.end.fromBufferAttribute(a,r),K.applyMatrix4(n);let o=new O,s=new O;X.distanceSqToSegment(K.start,K.end,s,o),s.distanceTo(o)<Z*.5&&t.push({point:s,pointOnLine:o,distance:X.origin.distanceTo(s),object:e,face:null,faceIndex:r,uv:null,uv1:null})}}function je(e,t,n){let r=t.projectionMatrix,i=e.material.resolution,a=e.matrixWorld,o=e.geometry,s=o.attributes.instanceStart,c=o.attributes.instanceEnd,l=Math.min(o.instanceCount,s.count),u=-t.near;X.at(1,U),U.w=1,U.applyMatrix4(t.matrixWorldInverse),U.applyMatrix4(r),U.multiplyScalar(1/U.w),U.x*=i.x/2,U.y*=i.y/2,U.z=0,W.copy(U),G.multiplyMatrices(t.matrixWorldInverse,a);for(let t=0,o=l;t<o;t++){if(V.fromBufferAttribute(s,t),H.fromBufferAttribute(c,t),V.w=1,H.w=1,V.applyMatrix4(G),H.applyMatrix4(G),V.z>u&&H.z>u)continue;if(V.z>u){let e=V.z-H.z,t=(V.z-u)/e;V.lerp(H,t)}else if(H.z>u){let e=H.z-V.z,t=(H.z-u)/e;H.lerp(V,t)}V.applyMatrix4(r),H.applyMatrix4(r),V.multiplyScalar(1/V.w),H.multiplyScalar(1/H.w),V.x*=i.x/2,V.y*=i.y/2,H.x*=i.x/2,H.y*=i.y/2,K.start.copy(V),K.start.z=0,K.end.copy(H),K.end.z=0;let o=K.closestPointToPointParameter(W,!0);K.at(o,Oe);let l=le.lerp(V.z,H.z,o),d=l>=-1&&l<=1,f=W.distanceTo(Oe)<Z*.5;if(d&&f){K.start.fromBufferAttribute(s,t),K.end.fromBufferAttribute(c,t),K.start.applyMatrix4(a),K.end.applyMatrix4(a);let r=new O,i=new O;X.distanceSqToSegment(K.start,K.end,i,r),n.push({point:i,pointOnLine:r,distance:X.origin.distanceTo(i),object:e,face:null,faceIndex:t,uv:null,uv1:null})}}}var Me=class extends S{constructor(e=new we,t=new Te({color:Math.random()*16777215})){super(e,t),this.isLineSegments2=!0,this.type=`LineSegments2`}computeLineDistances(){let e=this.geometry,t=e.attributes.instanceStart,n=e.attributes.instanceEnd,r=new Float32Array(2*t.count);for(let e=0,i=0,a=t.count;e<a;e++,i+=2)Ee.fromBufferAttribute(t,e),De.fromBufferAttribute(n,e),r[i]=i===0?0:r[i-1],r[i+1]=r[i]+Ee.distanceTo(De);let i=new k(r,2,1);return e.setAttribute(`instanceDistanceStart`,new E(i,1,0)),e.setAttribute(`instanceDistanceEnd`,new E(i,1,1)),this}raycast(e,t){let n=this.material.worldUnits,r=e.camera;if(r===null&&!n&&console.error(`LineSegments2: "Raycaster.camera" needs to be set in order to raycast against LineSegments2 while worldUnits is set to false.`),n===!1&&(this.material.resolution.x===0||this.material.resolution.y===0))return;let i=e.params.Line2===void 0?0:e.params.Line2.threshold||0;X=e.ray;let a=this.matrixWorld,o=this.geometry,s=this.material;Z=s.linewidth+i,o.boundingSphere===null&&o.computeBoundingSphere(),J.copy(o.boundingSphere).applyMatrix4(a);let c;if(c=n?Z*.5:ke(r,Math.max(r.near,J.distanceToPoint(X.origin)),s.resolution),J.radius+=c,X.intersectsSphere(J)===!1)return;o.boundingBox===null&&o.computeBoundingBox(),q.copy(o.boundingBox).applyMatrix4(a);let l;l=n?Z*.5:ke(r,Math.max(r.near,q.distanceToPoint(X.origin)),s.resolution),q.expandByScalar(l),X.intersectsBox(q)!==!1&&(n?Ae(this,t):je(this,r,t))}onBeforeRender(e){let t=this.material.uniforms;t&&t.resolution&&(e.getViewport(B),this.material.uniforms.resolution.value.set(B.z,B.w))}},Ne=3,Pe=2,Fe=40,Ie=.07,Le=[71,26,82,34],Q=xe,$=()=>matchMedia(`(max-width: 800px), (pointer: coarse)`).matches,Re=`
  uniform sampler2D tHeight; uniform float uRelief;
  varying vec2 vUv; varying float vH; varying vec3 vW;
  void main() {
    vUv = uv;
    float s = texture2D(tHeight, uv).r;
    vH = s;
    vec3 p = position; p.y += pow(s, 1.5) * uRelief;
    vec4 w = modelMatrix * vec4(p, 1.0); vW = w.xyz;
    gl_Position = projectionMatrix * viewMatrix * w;
  }`,ze=`
  uniform sampler2D tMay, tSep, tNormal, tMask, tCloud, tA, tB, tRamp, tSmoke;
  uniform float uSeason, uCloud, uDrape, uMix, uSmoke, uTime, uDim, uSea;
  uniform vec4 uBox, uGrid, uSmokeBox;
  varying vec2 vUv; varying float vH; varying vec3 vW;
  void main() {
    vec2 lonlat = vec2(mix(uBox.x, uBox.z, vUv.x), mix(uBox.y, uBox.w, vUv.y));
    vec3 col = mix(texture2D(tMay, vUv).rgb, texture2D(tSep, vUv).rgb, uSeason);
    vec2 mask = texture2D(tMask, vUv).rg;
    float india = smoothstep(0.35, 0.65, mask.r), land = smoothstep(0.35, 0.65, mask.g);

    vec3 n = texture2D(tNormal, vUv).rgb * 2.0 - 1.0; n = normalize(vec3(n.x, n.z, n.y));
    vec3 L = normalize(vec3(-0.62, 0.62, -0.48));
    float d = max(dot(n, L), 0.0);
    float flatLit = L.y;
    float lit = 0.42 + 0.589 * d / flatLit;
    float shade = mix(1.0, mix(mix(1.0, lit, 0.28), lit, india), land);

    // measured field, only where the grid has data
    vec2 g = vec2((lonlat.x - uGrid.x) / ${b.step.toFixed(2)} + 0.5, (lonlat.y - uGrid.y) / ${b.step.toFixed(2)} + 0.5) / uGrid.zw;
    vec2 fa = texture2D(tA, g).rg, fb = texture2D(tB, g).rg;
    vec2 f = mix(fa, fb, uMix);
    float valid = smoothstep(0.25, 0.6, f.g) * step(0.0, g.x) * step(g.x, 1.0) * step(0.0, g.y) * step(g.y, 1.0);
    vec3 fc = texture2D(tRamp, vec2(clamp(f.r / max(f.g, 0.01), 0.0, 1.0), 0.5)).rgb;
    col = mix(col, fc * mix(0.8, 1.0, dot(col, vec3(0.33))), uDrape * valid * mix(india, 1.0, uSea) * 0.94);

    // neighbours recede: pale relief, so the country carries the colour
    float lum = dot(col, vec3(0.3, 0.59, 0.11));
    vec3 pale = mix(vec3(0.80, 0.845, 0.835), vec3(0.95, 0.955, 0.94), lum);
    col = mix(col, pale, land * (1.0 - india) * 0.82 * (1.0 - uSea * uDrape));
    col *= shade;

    // sea: two slow ripples of light, no texture fetch
    float sea = 1.0 - land;
    float rip = sin(vW.x * 52.0 + uTime * 0.35 + sin(vW.z * 31.0 - uTime * 0.22) * 1.6) * sin(vW.z * 47.0 - uTime * 0.28 + sin(vW.x * 23.0) * 1.4);
    col += sea * rip * 0.012;
    vec3 V = normalize(cameraPosition - vW);
    col += sea * vec3(0.9, 0.97, 1.0) * pow(1.0 - max(V.y, 0.0), 4.0) * 0.35;

    // cloud shadow, offset away from the sun
    float cs = texture2D(tCloud, vUv + vec2(-0.012, 0.012)).r;
    col *= 1.0 - cs * uCloud * 0.34;

    // satellite smoke scene draped in its own box
    vec2 su = (lonlat - uSmokeBox.xy) / (uSmokeBox.zw - uSmokeBox.xy);
    vec2 e = smoothstep(0.0, 0.12, su) * smoothstep(0.0, 0.12, 1.0 - su);
    vec3 sm = texture2D(tSmoke, su).rgb;
    col = mix(col, pow(sm, vec3(0.86)) * 1.1 * mix(1.0, shade, 0.35), uSmoke * e.x * e.y);

    // edges dissolve into the page sky
    vec2 q = abs(vUv - 0.5) * 2.0;
    float a = (1.0 - smoothstep(0.66, 0.99, q.x)) * (1.0 - smoothstep(0.7, 0.99, q.y));
    float far = smoothstep(2.6, 7.5, distance(cameraPosition, vW));
    col = mix(col, vec3(0.86, 0.93, 0.945), far * 0.28);
    gl_FragColor = vec4(col, a * uDim);
  }`,Be=`
  uniform sampler2D tCloud; varying vec2 vUv;
  void main() {
    vUv = uv; vec3 p = position;
    p.y += textureLod(tCloud, uv, 4.5).r * 0.07;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.0);
  }`,Ve=`
  uniform sampler2D tCloud; uniform float uCloud; varying vec2 vUv;
  void main() {
    float c = texture2D(tCloud, vUv).r;
    vec2 px = vec2(1.0 / 1000.0);
    float l = c - texture2D(tCloud, vUv + vec2(-px.x, px.y) * 1.6).r;
    float l2 = c - texture2D(tCloud, vUv + vec2(-px.x, px.y) * 6.0).r;
    vec3 col = vec3(0.955, 0.97, 0.98) + l * 0.35 + l2 * 0.16;
    vec2 q = abs(vUv - 0.5) * 2.0;
    float a = c * (1.0 - smoothstep(0.62, 0.95, q.x)) * (1.0 - smoothstep(0.66, 0.95, q.y));
    gl_FragColor = vec4(min(col, 1.0), smoothstep(0.03, 0.75, a) * uCloud);
  }`,He=`
  uniform sampler2D tA, tB, tRamp; uniform float uMix, uRise, uSx, uSz;
  attribute vec2 cell; attribute vec3 base; varying vec3 vC; varying float vT;
  void main() {
    vec2 fa = texture2D(tA, cell).rg, fb = texture2D(tB, cell).rg;
    float v = mix(fa.r / max(fa.g, 0.01), fb.r / max(fb.g, 0.01), uMix);
    float on = step(0.16, v) * step(0.4, fa.g);
    float h = v * v * 0.62 * uRise * on;
    vec3 p = vec3(position.x * uSx, position.y * h, position.z * uSz) * (on > 0.0 && h > 0.001 ? 1.0 : 0.0) + base;
    vC = texture2D(tRamp, vec2(0.18 + v * 0.82, 0.5)).rgb * (normal.y > 0.5 ? 1.08 : normal.x < -0.5 ? 0.98 : normal.z > 0.5 ? 0.82 : 0.72);
    vT = position.y;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.0);
  }`,Ue=`
  uniform float uRise; varying vec3 vC; varying float vT;
  void main() { gl_FragColor = vec4(vC * mix(0.86, 1.0, vT), 0.94 * smoothstep(0.0, 0.12, uRise)); }`,We=`
  uniform sampler2D tHeight; varying vec2 vUv; varying vec3 vP;
  void main() {
    vUv = uv; vec3 p = position;
    if (p.y > -0.001) p.y += texture2D(tHeight, uv).r * 0.12;
    vP = p;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.0);
  }`,Ge=`
  uniform sampler2D tColor, tA, tB; uniform float uStorm, uDim, uTime; varying vec2 vUv; varying vec3 vP;
  float depthAt(vec2 uv) {
    vec3 a = texture2D(tA, uv).rgb, b = texture2D(tB, uv).rgb;
    float s = clamp(uStorm, 0.0, 5.0);
    float d = mix(0.0, a.r, clamp(s, 0.0, 1.0));
    d = mix(d, a.g, clamp(s - 1.0, 0.0, 1.0)); d = mix(d, a.b, clamp(s - 2.0, 0.0, 1.0));
    d = mix(d, b.r, clamp(s - 3.0, 0.0, 1.0)); return mix(d, b.g, clamp(s - 4.0, 0.0, 1.0));
  }
  void main() {
    vec3 col = texture2D(tColor, vUv).rgb;
    float d = depthAt(vUv);
    vec3 w = mix(vec3(0.12, 0.45, 0.86), vec3(0.04, 0.15, 0.52), smoothstep(0.1, 0.7, d));
    col = mix(col, w, smoothstep(0.02, 0.12, d));
    float lake = texture2D(tB, vUv).b;
    col = mix(col, vec3(0.10, 0.55, 0.60), smoothstep(0.4, 0.6, lake));
    gl_FragColor = vec4(col, uDim);
  }`,Ke=`
  uniform float uTime, uRain, uScale, uFall, uSize, uPale; attribute vec4 drop, move; attribute float amt; varying float vA, vStorm, vSlant;
  void main() {
    float ph = fract(drop.w + uTime * move.z);
    vec3 p = vec3(drop.x + move.x * ph, drop.y + uFall * (1.0 - ph), drop.z + move.y * ph);
    vec4 mv = modelViewMatrix * vec4(p, 1.0);
    gl_Position = projectionMatrix * mv;
    // screen slant of the motion: project a point a little further along the fall
    vec4 q = projectionMatrix * modelViewMatrix * vec4(p + vec3(move.x, -uFall, move.y) * 0.05, 1.0);
    vec2 d = q.xy / q.w - gl_Position.xy / gl_Position.w;
    vSlant = clamp(d.x / min(d.y, -1e-4), -1.0, 1.0);
    gl_PointSize = (10.0 + 6.0 * move.w) * uSize * uScale / max(-mv.z, 0.3);
    // appears under the cloud base, fades out just above the ground
    vA = uRain * (0.45 + 0.55 * amt) * smoothstep(0.0, 0.2, ph) * (1.0 - smoothstep(0.8, 1.0, ph));
    vStorm = move.w;
  }`,qe=`
  uniform float uPale; varying float vA, vStorm, vSlant;
  void main() {
    vec2 c = gl_PointCoord - 0.5; c.y = -c.y;
    vec2 dir = normalize(vec2(vSlant, -1.0));
    float across = abs(c.x * dir.y - c.y * dir.x), along = dot(c, dir);
    float w = mix(0.04, 0.055, vStorm);
    // soft across, faint tail (along < 0) to a brighter head (along > 0)
    float a = exp(-pow(across / w, 2.0)) * smoothstep(-0.48, 0.15, along) * (1.0 - smoothstep(0.3, 0.46, along));
    vec3 col = mix(vec3(0.42, 0.58, 0.74), vec3(0.93, 0.97, 1.0), exp(-pow(across / (0.55 * w), 2.0)));
    col = mix(col, col * vec3(0.82, 0.87, 0.95), vStorm);
    col = mix(col, vec3(0.86, 0.92, 0.98), uPale);  // close-up rain: soft pale streaks, no dark edge
    a *= vA;
    if (a < 0.015) discard;
    gl_FragColor = vec4(col, a);
  }`,Je=class{canvas;renderer;scene=new pe;camera=new ue(30,1,.02,60);s={pos:new O(.2,3.6,4.6),look:new O(0,0,-.1),shift:0,season:0,cloud:1,bank:1,white:0,drape:0,columns:0,mix:0,smoke:0,lines:1,states:0,sea:0,rain:0,city:0,storm:0};ready;loader=new se;u;india=new j;terrain;clouds;columns;colMat;outline;states;bank=new j;rainPts;rainMat;city;heights;dirty=!0;visible=!0;raf=0;t0=performance.now();ro;slow=0;dpr=Math.min(devicePixelRatio,$()?1.5:1.75);still=matchMedia(`(prefers-reduced-motion: reduce)`).matches;animate;fit=!0;constructor(e,t={}){this.canvas=e,this.animate=!!t.bank,this.renderer=new ye({canvas:e,alpha:!0,antialias:!0,powerPreference:`high-performance`}),this.renderer.setClearColor(0,0),this.renderer.outputColorSpace=ae;let n=new A(new Uint8Array([217,232,235,255]),1,1);n.needsUpdate=!0;let r=new A(new Uint8Array([0,0,0,255]),1,1);r.needsUpdate=!0;let i=new A(new Uint8Array([128,128,255,255]),1,1);i.needsUpdate=!0,this.u={tHeight:{value:r},tMay:{value:n},tSep:{value:n},tNormal:{value:i},tMask:{value:r},tCloud:{value:r},tA:{value:r},tB:{value:r},tRamp:{value:n},tSmoke:{value:r},uSeason:{value:0},uCloud:{value:0},uDrape:{value:0},uMix:{value:0},uSmoke:{value:0},uTime:{value:0},uSea:{value:0},uDim:{value:1},uRelief:{value:y},uRise:{value:0},uBox:{value:new D(...ne)},uGrid:{value:new D(b.lon0,b.lat0,b.w,b.h)},uSmokeBox:{value:new D(...Le)}},this.scene.add(this.india,this.camera),this.buildTerrain(),t.bank&&this.buildBank(),this.ready=this.load(),this.ro=new ResizeObserver(()=>this.resize()),this.ro.observe(e.parentElement),this.resize(),this.raf=requestAnimationFrame(this.frame)}tex(e,t=!0){return this.loader.loadAsync(e).then(e=>(e.colorSpace=``,e.minFilter=t?de:Q,e.generateMipmaps=t,e.anisotropy=Math.min(8,this.renderer.capabilities.getMaxAnisotropy()),e))}async load(){let e=(e,t)=>{this.u[e].value=t,this.touch()},[t,n]=await Promise.all([this.tex(`/geo/height.webp`,!1),this.tex(`/geo/mask.webp`),this.tex(`/geo/color_may_s.webp`).then(t=>{this.u.tMay.value.userData?.full||e(`tMay`,t)}),this.tex(`/geo/color_sep_s.webp`).then(t=>{this.u.tSep.value.userData?.full||e(`tSep`,t)})]);e(`tHeight`,t),e(`tMask`,n),this.readHeights(t.image),await this.buildLines();let r=(t,n)=>this.tex(n).then(n=>{n.userData.full=!0,e(t,n)});await Promise.all([r(`tNormal`,`/geo/normal.webp`),r(`tMay`,`/geo/color_may.webp`),r(`tCloud`,`/geo/clouds.webp`)]),(window.requestIdleCallback??(e=>setTimeout(e,600)))(()=>r(`tSep`,`/geo/color_sep.webp`))}buildTerrain(){let e=$()?240:420,t=new w(_.w,_.h,e,e);t.rotateX(-Math.PI/2);let n=new C({uniforms:this.u,vertexShader:Re,fragmentShader:ze,transparent:!0});this.terrain=new S(t,n),this.terrain.frustumCulled=!1,this.india.add(this.terrain);let r=new w(_.w,_.h,160,160);r.rotateX(-Math.PI/2),this.clouds=new S(r,new C({uniforms:this.u,vertexShader:Be,fragmentShader:Ve,transparent:!0,depthWrite:!1})),this.clouds.position.y=.3,this.clouds.renderOrder=5,this.clouds.frustumCulled=!1,this.india.add(this.clouds)}readHeights(e){let t=document.createElement(`canvas`);t.width=512,t.height=512;let n=t.getContext(`2d`,{willReadFrequently:!0});n.drawImage(e,0,0,512,512),this.heights={d:n.getImageData(0,0,512,512).data,w:512,h:512}}heightAt(e,t){let n=this.heights;if(!n)return 0;let[r,i]=te(e,t),a=Math.min(n.w-1,Math.max(0,Math.round(r*n.w))),o=Math.min(n.h-1,Math.max(0,Math.round(i*n.h)));return(n.d[(o*n.w+a)*4]/255)**1.5*y}elevation(e,t){return((this.heightAt(e,t)/y)**(1/1.5))**2*8e3}async buildLines(){let e=await fetch(`/geo/india.json`).then(e=>e.json()),t=(e,t)=>{let n=[];for(let r of e)for(let e=1;e<r.length;e++)for(let i of[r[e-1],r[e]]){let[e,r]=v(i[0],i[1]);n.push(e,this.heightAt(i[0],i[1])+t,r)}return new we().setPositions(n)},n=(e,t,n)=>{let r=new Me(e,new Te({color:t,linewidth:n,transparent:!0,opacity:0,depthWrite:!1}));return r.renderOrder=3,r.frustumCulled=!1,this.india.add(r),r};this.states=n(t(e.states,.004),16777215,1),this.outline=n(t(e.outline,.005),16777215,2),this.resize()}ensureColumns(){if(this.columns||!this.heights)return;let e=[],t=this.u.tMask.value.image,n=document.createElement(`canvas`);n.width=512,n.height=512;let r=n.getContext(`2d`);r.drawImage(t,0,0,512,512);let i=r.getImageData(0,0,512,512).data;for(let t=0;t<b.h;t++)for(let n=0;n<b.w;n++){let r=b.lon0+n*b.step,a=b.lat0+t*b.step,[o,s]=te(r,a);i[(Math.round(s*511)*512+Math.round(o*511))*4]>110&&e.push([n,t])}let a=new he(1,1,1);a.translate(0,.5,0);let o=new Float32Array(e.length*2),s=new Float32Array(e.length*3);e.forEach(([e,t],n)=>{let r=b.lon0+e*b.step,i=b.lat0+t*b.step,[a,c]=v(r,i);o.set([(e+.5)/b.w,(t+.5)/b.h],n*2),s.set([a,this.heightAt(r,i)-.002,c],n*3)});let c=new Se;c.index=a.index,c.setAttribute(`position`,a.attributes.position),c.setAttribute(`normal`,a.attributes.normal),c.setAttribute(`cell`,new R(o,2)),c.setAttribute(`base`,new R(s,3)),c.instanceCount=e.length,this.colMat=new C({uniforms:{...this.u,uSx:{value:.025*ee*.56},uSz:{value:.025*.56}},vertexShader:He,fragmentShader:Ue,transparent:!0});let l=new S(c,this.colMat);l.frustumCulled=!1,l.renderOrder=4,this.columns=l,this.india.add(l),this.touch()}rainLayer(e,t,n,r,i,a=1,o=0){this.rainMat||=new C({uniforms:{uTime:this.u.uTime,uRain:{value:0},uScale:{value:1},uFall:{value:Ie},uSize:{value:1},uPale:{value:0}},vertexShader:Ke,fragmentShader:qe,transparent:!0,depthWrite:!1}),this.rainMat.uniforms.uFall.value=i,this.rainMat.uniforms.uSize.value=a,this.rainMat.uniforms.uPale.value=o;let s=new be;s.setAttribute(`drop`,new F(t,4)),s.setAttribute(`move`,new F(n,4)),s.setAttribute(`amt`,new F(r,1)),s.setAttribute(`position`,new F(new Float32Array(t.length/4*3),3)),this.rainPts&&(this.rainPts.removeFromParent(),this.rainPts.geometry.dispose());let c=new ce(s,this.rainMat);c.frustumCulled=!1,c.renderOrder=6,e.add(c),this.rainPts=c,this.touch()}setRain(e,t,n){if(!e){this.rainPts&&=(this.rainPts.removeFromParent(),this.rainPts.geometry.dispose(),void 0),this.touch();return}let r=[],i=[],a=[],o=1,s=()=>(o=o*16807%2147483647,o/2147483647);for(let o=0;o<b.h;o++)for(let c=0;c<b.w;c++){let l=o*b.w+c,u=e[l];if(!(u>=Ne))continue;let d=t?.[l]??0,f=n?.[l]??0,p=Math.hypot(d,f)||0,m=Math.min(1,Math.max(0,(u-25)/45))*Math.min(1,Math.max(0,(p-6)/8)),h=Math.min(Fe,Math.max(1,Math.round(u/Pe))),g=Math.min(1,u/40);for(let e=0;e<h;e++){let e=b.lon0+c*b.step+(s()-.5)*b.step,t=b.lat0+o*b.step+(s()-.5)*b.step,[n,l]=v(e,t);r.push(n,this.heightAt(e,t),l,s()),i.push(d*.0025,-f*.0025,1.3+.5*s()+p*.04,m),a.push(g)}}this.rainLayer(this.india,new Float32Array(r),new Float32Array(i),new Float32Array(a),Ie)}setCityRain(e){if(!this.city)return;let{w:t,d:n,hAt:r}=this.city,i=Math.round(Math.min(1,e/250)*6e3),a=new Float32Array(i*4),o=new Float32Array(i*4),s=7,c=()=>(s=s*16807%2147483647,s/2147483647),l=Math.min(1,Math.max(0,(e-100)/120)),u=.015+.035*l;for(let e=0;e<i;e++){let i=c(),s=c();a.set([(i-.5)*t-u,r(i,s)+.004,(s-.5)*n,c()],e*4),o.set([u,0,1.6+.5*c()+.6*l,l],e*4)}this.rainLayer(this.city.mesh,a,o,new Float32Array(i).fill(.55+.45*Math.min(1,e/250)),.13,.6,1)}async buildBank(){this.camera.add(this.bank);let e=await Promise.all([4,5,6,2,3].map(e=>this.tex(`/photos/cloud${e}.webp`))),t=e=>{let t=Math.sin(e*91.7+13.3)*43758.5453;return t-Math.floor(t)},n=$()?18:30;for(let r=0;r<n;r++){let i=r/n*Math.PI*2+t(r)*.3,a=.6+t(r+50)*.42,o=new S(new w(1,.7),new ge({map:e[r%e.length],transparent:!0,depthTest:!1,depthWrite:!1,opacity:0,toneMapped:!1}));o.userData={x:.2+Math.cos(i)*a*1.2,y:-.02+Math.sin(i)*a*.8,z:-1.15-t(r+9)*.9,s:.5+t(r+31)*.5,p:t(r+4)*6.28,f:.5+t(r+77)*.6},o.renderOrder=20+r,o.frustumCulled=!1,t(r+3)>.5&&(o.scale.x=-1),this.bank.add(o)}this.touch()}async ensureCity(){if(this.city)return;let[e,t,n,r]=await Promise.all([`blr_height`,`blr_color`,`blr_flood_a`,`blr_flood_b`].map(e=>this.tex(`/geo/${e}.webp`,!e.includes(`height`))));if(this.city)return;let i=2*((13.25-12.7)/((77.9-77.3)*Math.cos(13*Math.PI/180))),a=$()?180:320,o=new w(2,i,a,a);o.rotateX(-Math.PI/2);let s=new C({uniforms:{tHeight:{value:e},tColor:{value:t},tA:{value:n},tB:{value:r},uStorm:{value:0},uDim:{value:0},uTime:this.u.uTime},vertexShader:We,fragmentShader:Ge,transparent:!0}),c=new j;c.add(new S(o,s));let l=e.image,u=document.createElement(`canvas`);u.width=u.height=256;let d=u.getContext(`2d`);d.drawImage(l,0,0,256,256);let f=d.getImageData(0,0,256,256).data,p=(e,t)=>f[(Math.round(t*255)*256+Math.round(e*255))*4]/255*.12,m=[],h=[],g=new ve(`#c9946a`),_=new ve(`#9a6a4c`),v=e=>{for(let t=0;t<200;t++){let[n,r]=e(t/200),[a,o]=e((t+1)/200),s=(e,t,n)=>[(e-.5)*2,n,(t-.5)*i],c=s(n,r,p(n,r)),l=s(a,o,p(a,o)),u=s(n,r,-.12),d=s(a,o,-.12);m.push(...c,...u,...l,...l,...u,...d);for(let e of[g,_,g,g,_,_])h.push(e.r,e.g,e.b)}};v(e=>[e,1]),v(e=>[e,0]),v(e=>[0,e]),v(e=>[1,e]);let y=new be;y.setAttribute(`position`,new N(m,3)),y.setAttribute(`color`,new N(h,3));let b=new ge({vertexColors:!0,side:2,transparent:!0});c.add(new S(y,b)),c.visible=!1,this.scene.add(c),this.city={mesh:c,mat:s,side:b,w:2,d:i,hAt:p},this.touch()}static field(e,t,n=!1){let{w:r,h:i}=b,a=new Uint8Array(r*i*4);for(let o=0;o<i;o++)for(let s=0;s<r;s++){let c=e[(n?i-1-o:o)*r+s],l=(o*r+s)*4,u=Number.isFinite(c),d=u?Math.min(1,Math.max(0,(c-t.lo)/(t.hi-t.lo)))**+t.gamma:0;a[l]=Math.round(d*255),a[l+1]=u?255:0,a[l+3]=255}let o=new A(a,r,i);return o.magFilter=o.minFilter=Q,o.needsUpdate=!0,o}setFields(e,t=e){this.u.tA.value=e,this.u.tB.value=t,this.touch()}setRamp(e){let t=new Uint8Array(1024);for(let n=0;n<256;n++)t.set([...g(e.stops,n/255),255],n*4);let n=new A(t,256,1);n.magFilter=n.minFilter=Q,n.needsUpdate=!0,this.u.tRamp.value=n,this.touch()}pick(e,t){let n=this.canvas.getBoundingClientRect(),r=new T((e-n.left)/n.width*2-1,-((t-n.top)/n.height)*2+1),i=new re;i.setFromCamera(r,this.camera);let a=i.ray.intersectPlane(new oe(new O(0,1,0),-.02),new O);return a?x(a.x,a.z):null}project(e,t){let[n,r]=v(e,t),i=new O(n,this.heightAt(e,t)+.01,r).project(this.camera),a=this.canvas.getBoundingClientRect();return{x:(i.x*.5+.5)*a.width,y:(-i.y*.5+.5)*a.height,ok:i.z<1&&Math.abs(i.x)<1.1&&Math.abs(i.y)<1.1}}touch(){this.dirty=!0}setVisible(e){this.visible=e,e&&this.touch()}resize(){let e=this.canvas.parentElement,t=e.clientWidth||1,n=e.clientHeight||1;this.renderer.setPixelRatio(this.dpr),this.renderer.setSize(t,n,!1),this.camera.aspect=t/n;for(let e of[this.outline,this.states])e?.material.resolution.set(t,n);this.touch()}onframe;last=0;frame=e=>{this.raf=requestAnimationFrame(this.frame);let t=!!this.rainPts&&this.s.rain>.01,n=(this.animate||t)&&!this.still&&e-this.last>32;if(!this.visible||document.hidden||!(this.dirty||n))return;let r=e-this.last;this.last=e,this.dirty&&r>28&&r<200?++this.slow>40&&this.dpr>1&&(this.dpr=Math.max(1,this.dpr-.25),this.slow=0,this.resize()):this.slow=Math.max(0,this.slow-1),this.dirty=!1,this.draw((e-this.t0)/1e3),this.onframe?.()};draw(e){let t=this.s,n=this.u;n.uTime.value=this.still?0:e,n.uSeason.value=t.season,n.uCloud.value=t.cloud,n.uDrape.value=t.drape,n.uMix.value=t.mix,n.uSmoke.value=t.smoke,n.uSea.value=t.sea,n.uRise.value=t.columns,n.uDim.value=1-t.city,this.india.visible=t.city<.99,this.clouds.visible=t.cloud>.01,this.columns&&(this.columns.visible=t.columns>.005),this.rainPts&&this.rainMat&&(this.rainPts.visible=t.rain>.01,this.rainMat.uniforms.uRain.value=t.rain,this.rainMat.uniforms.uScale.value=(this.canvas.clientHeight||600)*this.dpr*.006),this.outline&&(this.outline.material.opacity=t.lines*.95*(1-t.city),this.outline.visible=t.lines>.01),this.states&&(this.states.material.opacity=t.states*.5*(1-t.city),this.states.visible=t.states>.01),this.city&&(this.city.mesh.visible=t.city>.01,this.city.mat.uniforms.uStorm.value=t.storm,this.city.mat.uniforms.uDim.value=t.city,this.city.side.opacity=t.city);let r=this.camera;r.position.copy(t.pos),r.lookAt(t.look);let i=this.canvas.clientWidth||1,a=this.canvas.clientHeight||1,o=Math.max(1,1.25/r.aspect);o>1&&this.fit&&r.position.sub(t.look).multiplyScalar(Math.min(o,2.1)).add(t.look),t.shift&&i>900?r.setViewOffset(i,a,-t.shift*i,0,i,a):r.clearViewOffset(),r.updateProjectionMatrix();let s=1-t.bank,c=Math.tan(r.fov*Math.PI/360);if(this.bank.visible=t.bank>.004,this.bank.visible)for(let n of this.bank.children){let i=n.userData,a=-i.z,o=c*2*a*Math.max(1,r.aspect*.62),l=c*2*a,u=.55+s*2.6*i.f;n.position.set((i.x*u+Math.sin(e*.05*i.f+i.p)*.03)*o,(i.y*u+Math.cos(e*.04*i.f+i.p)*.012)*l,i.z);let d=i.s*l*(1+s*.9);n.scale.set(Math.sign(n.scale.x)*d*1.35,d*1.35,1),n.material.opacity=Math.max(0,t.bank)**.7*.96}this.renderer.render(this.scene,r)}destroy(){cancelAnimationFrame(this.raf),this.ro.disconnect(),this.scene.traverse(e=>{e.geometry?.dispose(),e.material&&(Array.isArray(e.material)?e.material:[e.material]).forEach(e=>e.dispose())});for(let e in this.u)this.u[e].value?.dispose?.();this.renderer.dispose()}},Ye=n(`<span class="svelte-1mcn6t5"> </span>`),Xe=n(`<div class="legend svelte-1mcn6t5"><p class="label"> </p> <div class="bar svelte-1mcn6t5"></div> <div class="t svelte-1mcn6t5"></div></div>`);function Ze(n,g){u(g,!0);var _=Xe(),v=i(_),y=p(v),b=e(v,2),x=e(b,2);f(x,21,()=>g.ramp.ticks,l,(e,n)=>{var r=Ye(),i=p(r,!0);o(e=>{c(r,`left:${e??``}%`),t(i,a(n))},[()=>h(g.ramp,a(n))*100]),d(e,r)}),s(x),s(_),o(e=>{t(y,`${g.title??``}${g.ramp.unit?`, ${g.ramp.unit}`:``}`),c(b,`background:${e??``}`)},[()=>m(g.ramp.stops)]),d(n,_),r()}export{Je as n,Ze as t};