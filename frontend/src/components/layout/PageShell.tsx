import type { ReactNode } from 'react'

interface PageShellProps {
  title: string
  description?: string
  extra?: ReactNode
  children: ReactNode
}

// 统一页面顶部标题区域，各页面引入后直接使用
export default function PageShell({ title, description, extra, children }: PageShellProps) {
  return (
    <div>
      <div
        style={{
          display: 'flex',
          alignItems: 'flex-start',
          justifyContent: 'space-between',
          marginBottom: 24,
        }}
      >
        <div>
          <h1
            style={{
              fontSize: 24,
              fontWeight: 600,
              color: '#111827',
              margin: 0,
              lineHeight: 1.3,
            }}
          >
            {title}
          </h1>
          {description && (
            <p style={{ fontSize: 14, color: '#6B7280', margin: '6px 0 0' }}>
              {description}
            </p>
          )}
        </div>
        {extra && <div>{extra}</div>}
      </div>
      {children}
    </div>
  )
}
