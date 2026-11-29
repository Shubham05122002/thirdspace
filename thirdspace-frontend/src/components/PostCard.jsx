import { Link } from 'react-router-dom';
import { Flag, Trash2 } from 'lucide-react';
import Card from './ui/Card';
import Avatar from './ui/Avatar';
import TagPill from './ui/TagPill';
import FollowButton from './FollowButton';
import { timeAgo } from '../lib/format';

const ICON_BUTTON =
  'flex size-9 shrink-0 items-center justify-center rounded-xl text-muted transition-colors hover:bg-track';

export default function PostCard({ post, onFollowChange, onDelete, onReport }) {
  return (
    <Card className="flex flex-col gap-3 p-4">
      <div className="flex items-center gap-2">
        <Link to={`/u/${post.authorId}`} className="flex min-w-0 flex-1 items-center gap-3">
          <Avatar name={post.displayName} size={40} />
          <div className="min-w-0">
            <strong className="block truncate text-[15px]">{post.displayName}</strong>
            <time dateTime={post.createdAt ?? undefined} className="text-xs text-muted">
              {timeAgo(post.createdAt)}
            </time>
          </div>
        </Link>

        {!post.isSelf && onFollowChange && (
          <FollowButton
            userId={post.authorId}
            following={post.isFollowing}
            onChange={(result) => onFollowChange(post.authorId, result)}
          />
        )}

        {post.isSelf && onDelete && (
          <button type="button" onClick={() => onDelete(post)} aria-label="Delete this post" className={ICON_BUTTON}>
            <Trash2 size={18} aria-hidden="true" />
          </button>
        )}

        {!post.isSelf && onReport && (
          <button type="button" onClick={() => onReport(post)} aria-label="Report this post" className={ICON_BUTTON}>
            <Flag size={18} aria-hidden="true" />
          </button>
        )}
      </div>

      <p className="whitespace-pre-wrap break-words leading-relaxed">{post.text}</p>

      {post.tags?.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {post.tags.map((tag) => (
            <TagPill key={tag} shared>{tag}</TagPill>
          ))}
        </div>
      )}
    </Card>
  );
}