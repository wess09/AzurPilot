import {useEffect, useRef, useState, type ComponentProps} from 'react'
import {ImageOff, LoaderCircle} from 'lucide-react'
import {cn} from '../lib/utils'
import {gameArtworkFallback} from '../lib/game-artwork'
import './RemoteImage.css'

type Props = Omit<ComponentProps<'img'>, 'ref'> & {fallbackSrc?: string; frameClassName?: string}

/** Remote loading feedback; changing src starts a fresh request state, including cached images. */
export function RemoteImage({src, fallbackSrc, frameClassName, ...props}: Props) {
  if (!src || !/^https?:\/\//.test(src)) return <img {...props} src={src}/>
  return <RemoteImageRequest key={src} {...props} src={src} fallbackSrc={fallbackSrc} frameClassName={frameClassName}/>
}

function RemoteImageRequest({src, fallbackSrc, frameClassName, onLoad, onError, ...props}: Props) {
  const sources = [src, src && gameArtworkFallback(src), fallbackSrc].filter((value): value is string => !!value)
  const [attempt, setAttempt] = useState(0)
  const imageSrc = sources[attempt]
  const [state, setState] = useState<'loading' | 'loaded' | 'error'>('loading')
  const image = useRef<HTMLImageElement>(null)
  useEffect(() => {
    if (image.current?.complete && image.current.naturalWidth > 0) setState('loaded')
  }, [imageSrc])
  return <span className={cn('remote-image', frameClassName)} data-image-state={state} aria-busy={state === 'loading'}>
    <img {...props} ref={image} src={imageSrc} onLoad={event => {setState('loaded'); onLoad?.(event)}} onError={event => {
      if (attempt + 1 < sources.length) {setAttempt(attempt + 1); setState('loading')}
      else setState('error')
      onError?.(event)
    }}/>
    {state === 'loading' && <LoaderCircle className="remote-image-loader spin" aria-hidden="true"/>}
    {state === 'error' && <ImageOff className="remote-image-error" aria-hidden="true"/>}
  </span>
}
